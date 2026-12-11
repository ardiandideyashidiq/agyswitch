
import rich_click as click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agyswitch.auth import login_flow
from agyswitch.desktop import (
    find_desktop_executable,
    get_desktop_state_db,
    is_desktop_installed,
    read_desktop_auth,
    restart_desktop,
)
from agyswitch.keyring import get_system_token
from agyswitch.quota import fetch_all_quotas
from agyswitch.runner import run_best, run_profile, switch_profile
from agyswitch.vault import (
    Profile,
    delete_profile,
    get_active_profile,
    list_profiles,
    load_profile,
    rename_profile,
    save_profile,
)

console = Console()

# Configure rich-click styling
click.rich_click.USE_RICH_MARKUP = True
click.rich_click.SHOW_ARGUMENTS = True
click.rich_click.GROUP_ARGUMENTS_OPTIONS = True
click.rich_click.STYLE_OPTIONS_PANEL_BORDER = "cyan"
click.rich_click.STYLE_COMMANDS_PANEL_BORDER = "bright_blue"


@click.group()
def cli() -> None:
    """[bold cyan]agyswitch[/bold cyan] - Modern profile & quota manager for Antigravity CLI."""


@cli.command("login")
@click.argument("name")
@click.option("--open", "open_browser", is_flag=True, default=False, help="Automatically open browser tab.")
@click.option("--port", type=int, default=None, help="Custom local port for OAuth redirect callback.")
def cmd_login(name: str, open_browser: bool, port: int | None) -> None:
    """Log in to a Google account and save it as a profile (reuses your existing browser)."""
    try:
        login_flow(profile_name=name, open_browser=open_browser, port=port)
    except Exception as e:
        console.print(f"[bold red]Login failed:[/bold red] {e}")
        raise click.Abort()


@cli.command("import")
@click.argument("name")
@click.option(
    "--from-desktop",
    is_flag=True,
    default=False,
    help="Import active credentials from Antigravity Desktop IDE (state.vscdb).",
)
def cmd_import(name: str, from_desktop: bool = False) -> None:
    """Import active machine credentials into a named profile."""
    if from_desktop:
        system_tok = read_desktop_auth()
        if not system_tok:
            console.print("[bold red]No active Antigravity Desktop credentials found.[/bold red]")
            raise click.Abort()
    else:
        system_tok = get_system_token()
        if not system_tok:
            console.print("[bold red]No active Antigravity credentials found on this machine.[/bold red]")
            raise click.Abort()

    profile = Profile.from_token_payload(name, system_tok)
    save_profile(profile)
    src_label = "Antigravity Desktop" if from_desktop else "active CLI"
    console.print(
        f"[bold green]Imported {src_label} credentials into profile [bold cyan]{name}[/bold cyan] "
        f"([white]{profile.email}[/white]).[/bold green]"
    )


@cli.command("list")
def cmd_list() -> None:
    """List all configured profiles."""
    profiles = list_profiles()
    if not profiles:
        console.print("[yellow]No profiles configured yet. Run [bold]agyswitch login <name>[/bold] to add one.[/yellow]")
        return

    active_name = get_active_profile()

    table = Table(title="Antigravity Profiles", border_style="cyan")
    table.add_column("Active", justify="center", style="bold green", width=8)
    table.add_column("Profile", style="bold cyan")
    table.add_column("Email", style="white")

    for p in profiles:
        is_active = "●" if p.name == active_name else ""
        table.add_row(is_active, p.name, p.email)

    console.print(table)


@cli.command("switch")
@click.argument("name")
@click.option("--no-desktop", is_flag=True, default=False, help="Do not sync credentials to Antigravity Desktop IDE.")
@click.option("--restart-desktop", is_flag=True, default=False, help="Restart Antigravity Desktop IDE after switching.")
def cmd_switch(name: str, no_desktop: bool = False, restart_desktop: bool = False) -> None:
    """Switch active profile for Antigravity CLI and Desktop IDE."""
    try:
        switch_profile(name, sync_desktop=not no_desktop, restart_desktop_app=restart_desktop)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}")
        raise click.Abort()


@cli.command("run", context_settings=dict(ignore_unknown_options=True))
@click.argument("name")
@click.argument("agy_args", nargs=-1, type=click.UNPROCESSED)
def cmd_run(name: str, agy_args: list[str]) -> None:
    """Run agy session with the specified profile."""
    code = run_profile(name, list(agy_args))
    raise SystemExit(code)


@cli.command("best", context_settings=dict(ignore_unknown_options=True))
@click.argument("agy_args", nargs=-1, type=click.UNPROCESSED)
def cmd_best(agy_args: list[str]) -> None:
    """Run agy with the profile having highest available quota."""
    code = run_best(list(agy_args))
    raise SystemExit(code)


@cli.command("b", context_settings=dict(ignore_unknown_options=True))
@click.argument("agy_args", nargs=-1, type=click.UNPROCESSED)
def cmd_b(agy_args: list[str]) -> None:
    """Short alias for 'best' (run agy with highest quota)."""
    cmd_best(agy_args)


@cli.command("quotas")
@click.option("--details", "-d", is_flag=True, help="List quota for every individual model.")
def cmd_quotas(details: bool = False) -> None:
    """Check quota across all profiles."""
    profiles = list_profiles()
    if not profiles:
        console.print("[yellow]No profiles configured. Run 'agyswitch login <name>' to add one.[/yellow]")
        return

    with console.status("[bold cyan]Fetching real-time quotas...[/bold cyan]"):
        results = fetch_all_quotas(profiles)

    def _quota_rank_key(res: dict) -> tuple:
        claude_min = min(
            (m["percentage"] for m in res.get("models", []) if not m.get("is_gemini")),
            default=0.0,
        )
        return (
            0 if res.get("error") else 1,
            res.get("min_gemini_quota", 0.0),
            res.get("avg_gemini_quota", 0.0),
            claude_min,
            res.get("profile", ""),
        )

    results.sort(key=_quota_rank_key)
    active_name = get_active_profile()

    for idx, res in enumerate(results):
        rank = len(results) - idx
        prof_name = res["profile"]
        is_active = " [bold green](Active)[/bold green]" if prof_name == active_name else ""
        tier = res.get("tier", "STANDARD")
        email = res.get("email", "")

        if res.get("error"):
            console.print(
                Panel(
                    f"[red]Error: {res['error']}[/red]",
                    title=f"[bold white]#{rank}[/bold white] {prof_name} ({email})",
                    border_style="red",
                )
            )
            continue

        models = res.get("models", [])
        gemini_models = [m for m in models if m.get("is_gemini")]
        claude_gpt_models = [m for m in models if not m.get("is_gemini")]

        col1_header = "Model" if details else "Category"
        table = Table(
            title=f"[bold white]#{rank}[/bold white] Profile: [bold cyan]{prof_name}[/bold cyan] ({email}) - Tier: [bold yellow]{tier}[/bold yellow]{is_active}",
            border_style="blue",
            show_header=True,
            header_style="bold magenta",
        )
        table.add_column(col1_header, style="white", min_width=22)
        table.add_column("5h Limit", justify="right", width=18)
        table.add_column("5h Reset", justify="center", width=10)
        table.add_column("Weekly Limit", justify="right", width=18)
        table.add_column("Weekly Reset", justify="center", width=12)

        def _format_bar(pct: float) -> str:
            color = "green" if pct > 40 else ("yellow" if pct > 15 else "red")
            bar_len = int(pct / 10)
            return f"[{color}]{'█' * bar_len}{'░' * (10 - bar_len)}[/] {pct:5.1f}%"

        def _format_optional_bar(pct: float | None) -> str:
            if pct is None:
                return "[dim]-[/dim]"
            return _format_bar(pct)

        def _format_weekly(weekly_str: str, wpct: float | None) -> str:
            if weekly_str and weekly_str != "-":
                if wpct is not None and wpct <= 0:
                    return f"[bold red]{weekly_str}[/bold red]"
                elif wpct is not None and wpct < 20:
                    return f"[yellow]{weekly_str}[/yellow]"
                else:
                    return f"[cyan]{weekly_str}[/cyan]"
            return "[dim]-[/dim]"

        def _add_summary_row(label: str, group_models: list[dict]) -> None:
            pct_5h = min(m.get("five_hour_percentage", m["percentage"]) for m in group_models)
            reset_5h = group_models[0].get("five_hour_reset_str", group_models[0].get("reset_str", "-"))
            wpcts = [m["weekly_percentage"] for m in group_models if m.get("weekly_percentage") is not None]
            w_pct = min(wpcts) if wpcts else None
            w_reset = group_models[0].get("weekly_reset_str", "-")
            table.add_row(
                label,
                _format_bar(pct_5h),
                reset_5h,
                _format_optional_bar(w_pct),
                _format_weekly(w_reset, w_pct),
            )

        if not models:
            table.add_row("[dim]No model quotas returned[/dim]", "[yellow]N/A[/yellow]", "-", "[dim]-[/dim]", "-")
        elif not details:
            # Summary view: GEMINI MODELS & CLAUDE AND GPT MODELS
            if gemini_models:
                _add_summary_row("GEMINI MODELS", gemini_models)
            if claude_gpt_models:
                _add_summary_row("CLAUDE AND GPT MODELS", claude_gpt_models)
        else:
            # Detailed view: list every model under its group
            if gemini_models:
                table.add_row("[bold cyan]GEMINI MODELS[/bold cyan]", "", "", "", "")
                for m in gemini_models:
                    pct_5h = m.get("five_hour_percentage", m["percentage"])
                    reset_5h = m.get("five_hour_reset_str", m.get("reset_str", "-"))
                    w_pct = m.get("weekly_percentage")
                    table.add_row(
                        f"  {m['name']}",
                        _format_bar(pct_5h),
                        reset_5h,
                        _format_optional_bar(w_pct),
                        _format_weekly(m.get("weekly_reset_str", "-"), w_pct),
                    )

            if claude_gpt_models:
                if gemini_models:
                    table.add_section()
                table.add_row("[bold magenta]CLAUDE AND GPT MODELS[/bold magenta]", "", "", "", "")
                for m in claude_gpt_models:
                    pct_5h = m.get("five_hour_percentage", m["percentage"])
                    reset_5h = m.get("five_hour_reset_str", m.get("reset_str", "-"))
                    w_pct = m.get("weekly_percentage")
                    table.add_row(
                        f"  {m['name']}",
                        _format_bar(pct_5h),
                        reset_5h,
                        _format_optional_bar(w_pct),
                        _format_weekly(m.get("weekly_reset_str", "-"), w_pct),
                    )

        console.print(table)
        console.print()

    if not details and results:
        console.print("[dim]Tip: Run 'agyswitch quotas --details' (or 'ags quotas -d') to list every individual model.[/dim]\n")


@cli.command("refresh")
@click.argument("name", required=False)
def cmd_refresh(name: str | None = None) -> None:
    """Force refresh tokens and tier cache from upstream API."""
    if name:
        profile = load_profile(name)
        if not profile:
            console.print(f"[bold red]Profile '{name}' not found.[/bold red]")
            raise click.Abort()
        profiles = [profile]
    else:
        profiles = list_profiles()
        if not profiles:
            console.print("[yellow]No profiles configured. Run 'agyswitch login <name>' to add one.[/yellow]")
            return

    with console.status("[bold cyan]Refreshing tokens and tier metadata...[/bold cyan]"):
        results = fetch_all_quotas(profiles, force_refresh_token=True, force_refresh_tier=True)

    table = Table(title="Refreshed Profiles", border_style="cyan")
    table.add_column("Profile", style="bold cyan")
    table.add_column("Email", style="white")
    table.add_column("Tier", style="bold yellow")
    table.add_column("Status")

    for res in results:
        if res.get("error"):
            table.add_row(res["profile"], res.get("email", ""), "-", f"[red]{res['error']}[/red]")
        else:
            table.add_row(res["profile"], res.get("email", ""), res.get("tier", "STANDARD"), "[green]OK[/green]")

    console.print(table)


@cli.command("rename")
@click.argument("old_name")
@click.argument("new_name")
def cmd_rename(old_name: str, new_name: str) -> None:
    """Rename an existing profile."""
    if rename_profile(old_name, new_name):
        console.print(
            f"[bold green]Renamed profile '[bold cyan]{old_name}[/bold cyan]' "
            f"to '[bold cyan]{new_name}[/bold cyan]'.[/bold green]"
        )
    else:
        console.print(f"[bold red]Profile '{old_name}' not found.[/bold red]")


@cli.command("delete")
@click.argument("name")
def cmd_delete(name: str) -> None:
    """Delete a profile."""
    if delete_profile(name):
        console.print(f"[bold green]Deleted profile '[bold cyan]{name}[/bold cyan]'.[/bold green]")
    else:
        console.print(f"[bold red]Profile '{name}' does not exist.[/bold red]")


@cli.command("desktop")
@click.option("--restart", is_flag=True, default=False, help="Restart/launch Antigravity Desktop IDE.")
def cmd_desktop(restart: bool = False) -> None:
    """Inspect or restart Antigravity Desktop IDE integration."""
    if restart:
        if restart_desktop(launch_if_stopped=True):
            console.print("[bold green]Restarted Antigravity Desktop IDE.[/bold green]")
        else:
            console.print("[bold red]Antigravity Desktop executable not found.[/bold red]")
            raise click.Abort()
        return

    db_path = get_desktop_state_db()
    exe = find_desktop_executable()
    installed = is_desktop_installed()
    console.print(f"[bold cyan]Antigravity Desktop[/bold cyan]: {'[green]Detected[/green]' if installed else '[yellow]Not detected[/yellow]'}")
    console.print(f"  State DB   : {db_path} ({'[green]exists[/green]' if db_path.is_file() else '[dim]missing[/dim]'})")
    console.print(f"  Executable : {' '.join(exe) if exe else '[dim]not found[/dim]'}")


@cli.command("web")
@click.option("--host", default="127.0.0.1", show_default=True, help="Host interface to bind.")
@click.option("--port", type=int, default=8765, show_default=True, help="Port to serve the Web UI on.")
@click.option("--no-open", is_flag=True, default=False, help="Do not automatically open the browser.")
def cmd_web(host: str, port: int, no_open: bool) -> None:
    """Launch the local FastAPI Web UI dashboard."""
    from agyswitch.web import run_web_server

    console.print(f"[bold green]Starting agyswitch Web UI at [underline]http://{host}:{port}[/underline][/bold green]")
    run_web_server(host=host, port=port, open_browser=not no_open)


@cli.command("ui")
@click.option("--host", default="127.0.0.1", show_default=True, help="Host interface to bind.")
@click.option("--port", type=int, default=8765, show_default=True, help="Port to serve the Web UI on.")
@click.option("--no-open", is_flag=True, default=False, help="Do not automatically open the browser.")
def cmd_ui(host: str, port: int, no_open: bool) -> None:
    """Short alias for 'web' (launch the local Web UI dashboard)."""
    from agyswitch.web import run_web_server

    console.print(f"[bold green]Starting agyswitch Web UI at [underline]http://{host}:{port}[/underline][/bold green]")
    run_web_server(host=host, port=port, open_browser=not no_open)


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
