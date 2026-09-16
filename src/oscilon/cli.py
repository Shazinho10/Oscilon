import argparse
import sys
from collections.abc import Callable, Sequence

from oscilon.application.generation_service import AppServices
from oscilon.domain.schemas import AnimationRequest, JobRecord, JobStatus
from oscilon.observability import LangfuseConfigError
from shared.config import get_settings
from shared.logging import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oscilon",
        description="Generate a reviewed STEM animation from the command line.",
    )
    parser.add_argument("prompt", help="Natural-language scientific animation request")
    parser.add_argument(
        "--director",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Run the director planning stage before code generation (on by default)",
    )
    parser.add_argument(
        "--visual-review",
        action="store_true",
        help="Enable VLM review and visual correction retries (disabled by default)",
    )
    parser.add_argument(
        "--voice-over",
        action="store_true",
        help="Generate and merge ElevenLabs narration (disabled by default)",
    )
    parser.add_argument(
        "--chat-id",
        type=str,
        default=None,
        help="The ID of the chat session to link this job to",
    )
    parser.add_argument(
        "--quality",
        choices=["l", "m", "h", "k"],
        default="h",
        help="Final render quality (default: h)",
    )
    parser.add_argument(
        "--max-duration",
        type=int,
        default=90,
        metavar="SECONDS",
        help="Maximum animation duration (default: 90)",
    )
    return parser


def run(
    argv: Sequence[str] | None = None,
    services_factory: Callable[[], AppServices] = AppServices,
) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)

    request = AnimationRequest(
        prompt=args.prompt,
        enable_director=args.director,
        enable_visual_review=args.visual_review,
        enable_voiceover=args.voice_over,
        final_quality=args.quality,
        max_duration_seconds=args.max_duration,
    )
    try:
        services = services_factory()
    except (LangfuseConfigError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    def report_created(record: JobRecord) -> None:
        print(f"Oscilon job: {record.id}", flush=True)
        if record.chat_id:
            print(f"Oscilon chat: {record.chat_id}", flush=True)

    print("Running generation, review, and rendering pipeline...", flush=True)
    record = services.run_local_cli_job(request, on_created=report_created, chat_id=args.chat_id)

    if record.status == JobStatus.COMPLETED and record.artifact:
        print(f"Animation created: {record.artifact.video_path}")
        return 0

    print(f"Oscilon failed: {record.error or 'unknown error'}", file=sys.stderr)
    return 1


def main() -> None:
    raise SystemExit(run())
