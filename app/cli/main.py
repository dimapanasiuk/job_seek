"""CLI: run one parsing job from the terminal."""

from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any

from app.config import get_settings
from app.db.session import SessionLocal
from app.logging_config import configure_logging
from app.providers.errors import FatalError, RetryableError
from app.providers.registry import default_fetch_request, list_provider_names
from app.repositories import parsing_jobs as parsing_jobs_repo
from app.runner import run_parsing_job

if TYPE_CHECKING:
    from app.providers.contract import FetchRequest


def _parse_since(value: str) -> datetime:
    """Parse ISO date or datetime; bare dates become start-of-day UTC."""
    raw = value.strip()
    try:
        parsed_date = date.fromisoformat(raw)
    except ValueError:
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    return datetime(
        parsed_date.year,
        parsed_date.month,
        parsed_date.day,
        tzinfo=UTC,
    )


def _build_parser() -> argparse.ArgumentParser:
    providers = list_provider_names()
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="Run jobseek fetch work without FastAPI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser(
        "fetch",
        help="Create or resume one ParsingJob and run the provider fetch.",
    )
    fetch.add_argument(
        "--provider",
        choices=providers,
        help="Provider name (required unless --job-id).",
    )
    fetch.add_argument(
        "--job-id",
        type=int,
        help="Resume an existing parsing job by id.",
    )
    fetch.add_argument(
        "--since",
        type=_parse_since,
        help="Only jobs on/after this ISO date or datetime (UTC).",
    )
    fetch.add_argument("--location", help="Canonical location filter.")
    fetch.add_argument("--category", help="Canonical category filter.")
    fetch.add_argument(
        "--max-pages",
        type=int,
        help="Cap pages fetched for this run.",
    )
    return parser


def _build_fetch_request(
    provider: str,
    *,
    since: datetime | None,
    location: str | None,
    category: str | None,
    max_pages: int | None,
) -> FetchRequest:
    settings = get_settings()
    base = default_fetch_request(provider, settings)
    updates: dict[str, Any] = {}
    if since is not None:
        updates["since"] = since
    if location is not None:
        updates["location"] = location
    if category is not None:
        updates["category"] = category
    if max_pages is not None:
        updates["max_pages"] = max_pages
    return base.model_copy(update=updates)


def _print_summary(payload: dict[str, Any]) -> None:
    lines = [
        f"parsing_job_id={payload.get('parsing_job_id')}",
        f"provider={payload.get('provider')}",
        f"status={payload.get('status')}",
        f"fetched={payload.get('fetched', 0)}",
        f"created={payload.get('created', 0)}",
        f"updated={payload.get('updated', 0)}",
        f"skipped_fresh={payload.get('skipped_fresh', 0)}",
        f"closed={payload.get('closed', 0)}",
        f"stopped_early={payload.get('stopped_early', False)}",
    ]
    error = payload.get("error")
    if error:
        lines.append(f"error={error}")
    print("\n".join(lines))


async def _run_fetch(args: argparse.Namespace) -> dict[str, Any]:
    if args.job_id is None and not args.provider:
        raise SystemExit("fetch requires --provider or --job-id")

    session = SessionLocal()
    try:
        if args.job_id is not None:
            job = parsing_jobs_repo.get(session, args.job_id)
            if job is None:
                raise SystemExit(f"parsing job not found: {args.job_id}")
            parsing_job_id = job.id
        else:
            request = _build_fetch_request(
                args.provider,
                since=args.since,
                location=args.location,
                category=args.category,
                max_pages=args.max_pages,
            )
            job = parsing_jobs_repo.create(
                session,
                provider=args.provider,
                params=request.model_dump(mode="json"),
            )
            session.commit()
            parsing_job_id = job.id

        try:
            return await run_parsing_job(session, parsing_job_id)
        except (RetryableError, FatalError, Exception):
            session.refresh(job)
            return {
                "parsing_job_id": job.id,
                "provider": job.provider,
                "status": job.status,
                "fetched": job.fetched,
                "created": job.created,
                "updated": job.updated,
                "skipped_fresh": job.skipped_fresh,
                "closed": 0,
                "stopped_early": False,
                "error": job.error,
            }
    finally:
        session.close()


def main(argv: list[str] | None = None) -> int:
    """Parse CLI args and run the selected command. Returns process exit code."""
    configure_logging()
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command != "fetch":
        parser.error(f"unknown command: {args.command}")

    result = asyncio.run(_run_fetch(args))
    _print_summary(result)
    return 0 if result.get("status") == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())
