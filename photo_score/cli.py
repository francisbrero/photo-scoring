"""CLI for photo scoring."""

import logging
from contextlib import nullcontext
from pathlib import Path
from typing import Annotated, Optional

import typer
import yaml

from photo_score.config import ScoringConfig, get_default_config, load_config
from photo_score.config.schema import ModelConfig
from photo_score.inference.client import ProviderUnavailableError
from photo_score.inference.errors import InferenceError
from photo_score.inference.factory import create_inference_client
from photo_score.inference.quick import QuickClient
from photo_score.ingestion.discover import DEFAULT_EXTENSIONS, discover_images
from photo_score.output.csv_writer import write_csv
from photo_score.scoring.composite import CompositeResult
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord, PhotoChangedError, ScoringResult
from photo_score.triage import blind, travel
from photo_score.triage.comparison import ComparisonDetails
from photo_score.triage.keepers import KeeperReport
from photo_score.triage.keepers import keeper_percent as _test_percent
from photo_score.triage.reference import collection_id

app = typer.Typer(
    name="photo-score",
    help="Score photo collections using vision models.",
    add_completion=False,
)
blind_app = typer.Typer(
    help="Compare with an independent edit using local contact sheets.",
    add_completion=False,
)
app.add_typer(blind_app, name="blind")


@app.command()
def replay(
    top: Annotated[
        str, typer.Option("--top", help="Review 5% through 100% in steps of 5%.")
    ] = "30%",
    travel_edit: Annotated[
        str, typer.Option("--travel-edit", help="Use primary, same, shuffled or all.")
    ] = "primary",
    trip: Annotated[
        Optional[int], typer.Option(help="Show one trip from 84 to 95.")
    ] = None,
    as_json: Annotated[
        bool, typer.Option("--json", help="Print machine-readable counts.")
    ] = False,
) -> None:
    """Compare five rankings on 12 fixed trips offline, without photos or inference."""
    import json

    from photo_score.triage import replay as fixed

    try:
        result = fixed.compare(top, travel_edit, trip)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(json.dumps(result) if as_json else fixed.table(result))


@blind_app.command("prepare")
def prepare_edit(
    source: Path,
    packet: Path,
    shuffle: Annotated[bool, typer.Option(help="Use the second fixed order.")] = False,
) -> None:
    """Make numbered sheets in a new folder, without scoring or uploading."""
    try:
        blind.prepare(source, packet, shuffle=shuffle)
    except blind.EDIT_ERRORS as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f"Show the independent editor only {packet / 'sheets'}")


@blind_app.command("seal")
def seal_edit(
    source: Path,
    packet: Path,
    reply: Annotated[
        list[str], typer.Argument(help="Reply code followed by the photo numbers.")
    ],
) -> None:
    """Verify an independent reply and save original copies for triage --keepers."""
    try:
        code, numbers = blind.parse_reply(" ".join(reply))
        keepers = blind.seal(source, packet, code, numbers)
    except blind.EDIT_ERRORS as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f"Keeper folder {keepers}")


def setup_logging(verbose: bool) -> None:
    """Configure logging based on verbosity."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%H:%M:%S",
    )


def _scoring_config(path: Path | None, backend: str | None = None) -> ScoringConfig:
    """Keep weights-only configs offline, including on a later rescore."""
    try:
        config = load_config(path) if path else get_default_config()
    except (ValueError, yaml.YAMLError, OSError) as exc:
        typer.echo(f"Invalid scoring config {path}: {exc}", err=True)
        raise typer.Exit(1) from exc

    specified = config.model.model_fields_set
    backend = backend or (
        config.model.backend if specified & {"backend", "name"} else "quick"
    )
    if backend == "quick":
        config.model = ModelConfig(
            name=QuickClient.model_name,
            version=QuickClient.model_version,
            backend="quick",
        )
    elif backend == "local" and (
        not config.model.name.startswith("local/")
        or config.model.name == QuickClient.model_name
    ):
        from photo_score.inference.local.qwen_client import QwenLocalClient

        config.model = ModelConfig(
            name=QwenLocalClient.model_name,
            version=QwenLocalClient.model_version,
            backend="local",
        )
    else:
        config.model.backend = backend
    return config


def _check_output(path: Path, overwrite: bool) -> None:
    if path.is_dir() or (path.exists() and path.suffix.lower() in DEFAULT_EXTENSIONS):
        typer.echo(f"Choose a CSV output path. Refusing to replace {path}.", err=True)
        raise typer.Exit(1)
    if path.exists() and not overwrite:
        typer.echo(f"Error: Output file {path} exists. Use --overwrite to replace.")
        raise typer.Exit(1)


@app.command()
def run(
    input_dir: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Root directory to scan for images.",
            exists=True,
            file_okay=False,
            dir_okay=True,
            resolve_path=True,
        ),
    ],
    output_file: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output CSV file path.",
            resolve_path=True,
        ),
    ],
    config_file: Annotated[
        Optional[Path],
        typer.Option(
            "--config",
            "-c",
            help="Scoring configuration YAML file.",
            exists=True,
            file_okay=True,
            dir_okay=False,
            resolve_path=True,
        ),
    ] = None,
    backend: Annotated[
        Optional[str],
        typer.Option(
            "--backend",
            "-b",
            help="Inference backend: quick (offline), cloud, local (Qwen), or auto.",
        ),
    ] = None,
    saved_only: Annotated[
        bool,
        typer.Option(
            "--saved-only",
            help="Export existing ratings only. Stop without writing if any are missing.",
        ),
    ] = False,
    overwrite: Annotated[
        bool,
        typer.Option(
            "--overwrite",
            help="Overwrite output file if it exists.",
        ),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose output.",
        ),
    ] = False,
    extensions: Annotated[
        Optional[str],
        typer.Option(
            "--extensions",
            "-e",
            help="Comma-separated list of file extensions (e.g., '.jpg,.png').",
        ),
    ] = None,
) -> None:
    """Rank photos offline by default. Choose a backend or named model for AI."""
    setup_logging(verbose)
    logger = logging.getLogger(__name__)

    _check_output(output_file, overwrite)
    config = _scoring_config(config_file, backend)
    effective_backend = config.model.backend
    if saved_only and effective_backend not in ("quick", "local", "cloud"):
        raise typer.BadParameter("Choose quick, local or cloud for --saved-only.")
    if effective_backend in ("cloud", "auto") and config.model.name.startswith(
        "local/"
    ):
        typer.echo("Use a cloud model configuration with this backend.", err=True)
        raise typer.Exit(1)

    # Parse extensions
    ext_set = None
    if extensions:
        ext_set = {ext.strip().lower() for ext in extensions.split(",")}
        # Ensure extensions have leading dot
        ext_set = {ext if ext.startswith(".") else f".{ext}" for ext in ext_set}
    else:
        ext_set = DEFAULT_EXTENSIONS

    # Discover images
    typer.echo(f"Scanning {input_dir} for images...")
    images = discover_images(input_dir, ext_set)

    if not images:
        typer.echo("No images found.")
        raise typer.Exit(code=0)

    typer.echo(f"Found {len(images)} images.")

    results: list[ScoringResult] = []
    exit_code = 0
    try:
        if saved_only:
            typer.echo("Using saved reviews only. No models will run.")
            context = nullcontext(None)
        else:
            context = create_inference_client(
                backend=effective_backend,
                model_name=config.model.name,
                model_version=config.model.version,
            )
        with context as client:
            pipeline = ScoringPipeline(config, Cache(), client)
            typer.echo(
                f"Using {effective_backend} backend: {pipeline.name} ({pipeline.version})"
            )
            with typer.progressbar(images, label="Processing images") as progress:
                for image in progress:
                    try:
                        result = pipeline.process(image)
                    except ProviderUnavailableError as exc:
                        typer.echo(f"Batch stopped. {exc}", err=True)
                        exit_code = 1
                        break
                    except (InferenceError, OSError, ValueError) as exc:
                        logger.warning("Failed to analyze %s: %s", image.filename, exc)
                        continue
                    if result:
                        results.append(result)
    except (InferenceError, ValueError) as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)
    except KeyboardInterrupt:
        if saved_only:
            typer.echo("Interrupted. Output unchanged.", err=True)
            raise typer.Exit(130)
        typer.echo("\nInterrupted. Saving partial results...")
        exit_code = 130

    # Write output
    if saved_only and len(results) != len(images):
        typer.echo(
            f"Found saved ratings for {len(results)} of {len(images)} photos. "
            "Check the model and revision. Output unchanged.",
            err=True,
        )
        raise typer.Exit(1)
    if results:
        write_csv(results, output_file, config)
        pipeline.cache.record_ranking(
            collection_id(images), None, image_ids=(r.image_id for r in results)
        )
        typer.echo(f"\nResults written to {output_file}")
        typer.echo(f"Processed: {len(results)} images")
        typer.echo(f"Cache hits: {pipeline.hits}, Cache misses: {pipeline.misses}")
        if exit_code:
            raise typer.Exit(exit_code)
    else:
        typer.echo("No images were scored.", err=True)
        raise typer.Exit(exit_code or 1)


@app.command()
def rescore(
    input_dir: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Root directory to scan for images.",
            exists=True,
            file_okay=False,
            dir_okay=True,
            resolve_path=True,
        ),
    ],
    output_file: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output CSV file path.",
            resolve_path=True,
        ),
    ],
    config_file: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Scoring configuration YAML file.",
            exists=True,
            file_okay=True,
            dir_okay=False,
            resolve_path=True,
        ),
    ],
    overwrite: Annotated[
        bool,
        typer.Option(
            "--overwrite",
            help="Overwrite output file if it exists.",
        ),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose output.",
        ),
    ] = False,
) -> None:
    """Re-score images using cached attributes with a new configuration.

    This command does not run inference - it only uses cached attribute data.
    """
    setup_logging(verbose)
    _check_output(output_file, overwrite)
    config = _scoring_config(config_file)

    # Discover images
    typer.echo(f"Scanning {input_dir} for images...")
    images = discover_images(input_dir)

    if not images:
        typer.echo("No images found.")
        raise typer.Exit(code=0)

    typer.echo(f"Found {len(images)} images.")

    pipeline = ScoringPipeline(config, Cache())
    results = [result for image in images if (result := pipeline.process(image))]
    missing = pipeline.misses

    # Write output
    if results:
        write_csv(results, output_file, config)
        pipeline.cache.record_ranking(
            collection_id(images), None, image_ids=(r.image_id for r in results)
        )
        typer.echo(f"\nResults written to {output_file}")
        typer.echo(f"Scored: {len(results)} images")
        if missing:
            typer.echo(f"Skipped (no cache): {missing} images")
    else:
        typer.echo(
            "No cached data for this model and revision. Check --config.", err=True
        )
        raise typer.Exit(1)


@app.command()
def calibrate(
    input_dir: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Directory containing images to calibrate on.",
            exists=True,
            file_okay=False,
            dir_okay=True,
            resolve_path=True,
        ),
    ],
    output_file: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output CSV file for calibration results.",
            resolve_path=True,
        ),
    ],
    max_images: Annotated[
        Optional[int],
        typer.Option(
            "--max-images",
            "-n",
            min=1,
            help="Maximum number of images to test.",
        ),
    ] = 10,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose output.",
        ),
    ] = False,
) -> list[CompositeResult]:
    """Calibrate composite scoring using multiple vision models.

    Compare Qwen and Gemini, then generate a critique.
    """
    from photo_score.output.calibration import save_calibration_results
    from photo_score.scoring.composite import CompositeScorer

    setup_logging(verbose)
    _check_output(output_file, overwrite=True)

    # Discover images
    typer.echo(f"Scanning {input_dir} for images...")
    images = discover_images(input_dir)
    if max_images:
        images = images[:max_images]

    if not images:
        typer.echo("No images found.")
        raise typer.Exit(code=0)

    typer.echo(f"Found {len(images)} images for calibration.")
    typer.echo(
        "Each image requires 7 API calls (features, two judges per category, metadata and critique)"
    )
    typer.echo(f"Total API calls: {len(images) * 7}\n")

    try:
        scorer = CompositeScorer()
    except InferenceError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    results = []
    cache = Cache()
    collection = collection_id(images)

    try:
        for i, image in enumerate(images):
            typer.echo(f"\n[{i + 1}/{len(images)}] Processing {image.filename}...")

            try:
                result = scorer.score_image(image.file_path, include_features=True)
            except InferenceError as exc:
                typer.echo(f"Skipped {image.filename}: {exc}", err=True)
                continue
            result.image_path = image.relative_path
            cache.record_ranking(collection, None, image_ids=[image.image_id])
            results.append(result)

            # Print summary
            typer.echo(f"  Final Score: {result.final_score:.1f}/100")
            typer.echo(
                f"  Aesthetic: {result.aesthetic_score:.3f} | Technical: {result.technical_score:.3f}"
            )
            typer.echo(
                f"  Scene: {result.features.scene_type} | Lighting: {result.features.lighting}"
            )

            # Show model agreement
            aes_scores = [
                f"{s.model_id.split('/')[-1][:8]}={((s.composition + s.subject_strength + s.visual_appeal) / 3):.2f}"
                for s in result.aesthetic_scores
                if s.success
            ]
            typer.echo(f"  Model scores: {', '.join(aes_scores)}")

    except KeyboardInterrupt:
        typer.echo("\nInterrupted. Saving partial results...")
    finally:
        scorer.close()

    if not results:
        typer.echo("No calibration scores available.", err=True)
        raise typer.Exit(1)
    save_calibration_results(results, output_file)
    typer.echo(f"Saved {len(results)} reviews to {output_file}")
    return results


@app.command()
def benchmark(
    input_dir: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Directory containing images to benchmark.",
            exists=True,
            file_okay=False,
            dir_okay=True,
            resolve_path=True,
        ),
    ],
    output_file: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output CSV file for benchmark results.",
            resolve_path=True,
        ),
    ],
    models: Annotated[
        Optional[str],
        typer.Option(
            "--models",
            "-m",
            help="Comma-separated list of model keys to benchmark. Use 'list' to see available models.",
        ),
    ] = None,
    tasks: Annotated[
        Optional[str],
        typer.Option(
            "--tasks",
            "-t",
            help="Comma-separated tasks to run: aesthetic,technical,metadata. Default: all.",
        ),
    ] = None,
    max_images: Annotated[
        Optional[int],
        typer.Option(
            "--max-images",
            "-n",
            min=1,
            help="Maximum number of images to test.",
        ),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose output.",
        ),
    ] = False,
) -> None:
    """Benchmark multiple vision models on photo scoring tasks.

    Compare different models' scoring behavior, latency, and cost.
    """
    from photo_score.benchmark.models import DEFAULT_BENCHMARK_MODELS, VISION_MODELS
    from photo_score.benchmark.runner import BenchmarkRunner

    setup_logging(verbose)

    # Handle 'list' command
    if models == "list":
        typer.echo("\nAvailable vision models for benchmarking:\n")
        typer.echo(f"{'Key':<20} {'Name':<25} {'Input $/M':<12} {'Output $/M':<12}")
        typer.echo("-" * 70)
        for key, config in VISION_MODELS.items():
            typer.echo(
                f"{key:<20} {config.name:<25} ${config.input_cost_per_m:<11.3f} ${config.output_cost_per_m:<11.3f}"
            )
        typer.echo(f"\nDefault models: {', '.join(DEFAULT_BENCHMARK_MODELS)}")
        return

    # Parse models
    if models:
        model_keys = [m.strip() for m in models.split(",")]
    else:
        model_keys = DEFAULT_BENCHMARK_MODELS

    # Parse tasks
    task_list = None
    if tasks:
        task_list = [t.strip() for t in tasks.split(",")]

    typer.echo(f"Benchmarking models: {', '.join(model_keys)}")
    typer.echo(f"Tasks: {task_list or ['aesthetic', 'technical', 'metadata']}")
    typer.echo(f"Image directory: {input_dir}")

    if not set(model_keys) <= VISION_MODELS.keys() or not set(task_list or []) <= {
        "aesthetic",
        "technical",
        "metadata",
    }:
        typer.echo("Check benchmark model and task names.", err=True)
        raise typer.Exit(1)
    try:
        runner = BenchmarkRunner()
    except InferenceError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    with runner.client:
        result = runner.run_benchmark(
            image_dir=input_dir,
            model_keys=model_keys,
            tasks=task_list,
            max_images=max_images,
        )

    runner.save_results(result, output_file)
    if result.collection_id and result.rated_ids:
        Cache().record_ranking(result.collection_id, None, image_ids=result.rated_ids)
    runner.print_summary(result)


@app.command()
def triage(
    input_dir: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Directory containing images to triage.",
            exists=True,
            file_okay=False,
            dir_okay=True,
            resolve_path=True,
        ),
    ],
    output_dir: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for symlinks to selected photos.",
            resolve_path=True,
        ),
    ],
    top: Annotated[
        str,
        typer.Option(
            "--top",
            "-t",
            help="Target selection: percentage (e.g., '10%%') or count (e.g., '50').",
        ),
    ],
    criteria: Annotated[
        str,
        typer.Option(
            "--criteria",
            "-c",
            help="Pick standout, quality, portfolio, keepers (offline selection) or a cloud instruction.",
        ),
    ] = "",
    backend: Annotated[
        str,
        typer.Option(
            "--backend",
            help="Use quick estimates, apple, apple-highlights, apple-editor (Curator), apple-siglip, apple-siglip-qwen, apple-scenes, apple-five (Five together), apple-curator, curator, local Qwen, or paid cloud grids.",
        ),
    ] = "quick",
    saved_only: Annotated[
        bool,
        typer.Option(
            "--saved-only",
            help="Require existing quick, local Qwen or offline keeper scores. Stop if any are missing.",
        ),
    ] = False,
    aesthetic_weight: Annotated[
        int | None,
        typer.Option(
            "--aesthetic-weight",
            min=0,
            max=100,
            help="Match the desktop weight slider for quick or local Portfolio scores (0–100).",
        ),
    ] = None,
    per_folder: Annotated[
        bool,
        typer.Option(
            "--per-folder",
            help="Rank each containing folder separately. Round each percentage down, even to zero.",
        ),
    ] = False,
    group_similar: Annotated[
        bool,
        typer.Option(
            "--group-similar",
            help="Show one per burst first. Compare similar frames and nearby reframes.",
        ),
    ] = False,
    compare_similar: Annotated[
        bool,
        typer.Option(
            "--compare-similar",
            help="List up to five possible repeats within each shortlist. Works with apple, apple-scenes and apple-five. Keeps all picks.",
        ),
    ] = False,
    keepers: Annotated[
        Path | None,
        typer.Option(
            "--keepers",
            help="Check the shortlist against an independent folder of original keepers.",
            exists=True,
            file_okay=False,
            resolve_path=True,
        ),
    ] = None,
    travel_edit: Annotated[
        str | None,
        typer.Option(
            "--travel-edit",
            help="Use primary, same, shuffled or all from a travel test batch. All compares three edits with primary as the target. Sets --per-folder.",
        ),
    ] = None,
    check_blind: Annotated[
        bool,
        typer.Option(
            "--check-blind",
            help="Compare against the sealed blind review from the desktop app.",
        ),
    ] = False,
    compare_edits: Annotated[
        bool,
        typer.Option(
            "--compare-edits",
            help="List filenames and ranks for the app and reference picks at equal sizes.",
        ),
    ] = False,
    test_summary: Annotated[
        Path | None,
        typer.Option(
            "--test-summary",
            help="Save the actual keeper test to a new .txt file without paths or IDs.",
            dir_okay=False,
        ),
    ] = None,
    passes: Annotated[
        int,
        typer.Option(
            "--passes",
            "-p",
            help="Cloud passes (1=coarse only, 2=coarse+fine).",
        ),
    ] = 2,
    overwrite: Annotated[
        bool,
        typer.Option(
            "--overwrite",
            help="Overwrite output directory if it exists.",
        ),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose output.",
        ),
    ] = False,
) -> None:
    """Shortlist distinct photos using local scores or opt-in cloud contact sheets.

    Local estimates and Qwen reuse saved reviews. Cloud grids send thumbnails
    for comparison and incur provider charges.

    Examples:
        # Select top 10% of photos with stand-out potential
        photo-score triage -i ./vacation -o ./best --top 10%

        # Pick varied scenes from a trip with Apple Vision on macOS 15+
        photo-score triage -i ./vacation -o ./highlights --top 5% --backend apple-highlights
        photo-score triage -i ./vacation -o ./edit --top 30% --backend apple-editor
        photo-score triage -i ./vacation -o ./edit --top 30% --backend apple-siglip
        photo-score triage -i ./vacation -o ./combined --top 30% --backend apple-siglip-qwen

        # Set up scene coverage once on Apple silicon, then rank offline
        photo-score models download --siglip
        photo-score models download --qwen-vision
        photo-score models download --scene-models
        photo-score triage -i ./vacation -o ./scenes --top 30% --backend apple-scenes

        # Choose five photos as a set using the same installed scene models
        photo-score triage -i ./vacation -o ./five --top 5 --backend apple-five

        # Check the offline Curator against previously chosen originals
        photo-score triage -i ./vacation -o ./best --top 30% --backend curator --keepers ./chosen

        # Select the best 50 photos using offline Qwen reviews
        photo-score triage -i ./vacation -o ./best --top 50 --backend local -c portfolio

        # Use custom criteria
        photo-score triage -i ./vacation -o ./best --top 10% --backend cloud -c "dramatic skies"
    """
    from photo_score.triage.collections import collections, rank_collections, trial_hash
    from photo_score.triage.comparison import cached_reviews, library_name
    from photo_score.triage.local import (
        CRITERIA,
        ratings_from_reviews,
        review_ratings,
        unique_photos,
    )
    from photo_score.triage.output import check_test_output, create_selection_folder
    from photo_score.triage.reference import (
        check_separate_folders,
        contains_directory,
        read_strongest,
        reference_for,
    )
    from photo_score.triage.repeats import RULES, compare_picks
    from photo_score.triage.selection import (
        KEEPER_MODES,
        QWEN_VISION_MODES,
        SCENE_MODES,
        VISUAL_PASS_NAMES,
        check_visual_cache,
        keeper_ratings,
    )
    from photo_score.triage.selector import TriageResult, TriageSelector

    setup_logging(verbose)
    logger = logging.getLogger(__name__)

    if backend not in ("quick", "local", *KEEPER_MODES, "cloud"):
        raise typer.BadParameter(
            "Choose quick, local, apple, apple-highlights, apple-editor, apple-siglip, apple-siglip-qwen, apple-scenes, apple-five, apple-curator, curator or cloud."
        )
    if compare_similar and backend not in RULES:
        raise typer.BadParameter(
            "--compare-similar requires --backend apple, apple-scenes or apple-five."
        )
    if saved_only and backend == "cloud":
        raise typer.BadParameter("--saved-only requires an offline triage method.")
    if aesthetic_weight is not None:
        if backend not in ("quick", "local") or criteria not in ("", "portfolio"):
            raise typer.BadParameter(
                "Use --aesthetic-weight with quick or local Portfolio."
            )
        criteria = "portfolio"
    criteria = criteria or ("keepers" if backend in KEEPER_MODES else "standout")
    method, label = backend, criteria
    if aesthetic_weight is not None:
        method, label = "library", library_name(backend, aesthetic_weight)
    if backend in KEEPER_MODES and criteria != "keepers":
        raise typer.BadParameter("This model ranks for keepers. Omit --criteria.")
    if travel_edit is not None:
        if keepers or check_blind:
            raise typer.BadParameter("Use a single reference with --travel-edit.")
        if backend == "cloud":
            raise typer.BadParameter("Travel tests require an offline mode.")
        if contains_directory(input_dir, output_dir) or (
            test_summary and contains_directory(input_dir, test_summary)
        ):
            raise typer.BadParameter("Save results outside the travel test batch.")
        try:
            input_dir, keepers = travel.directories(input_dir, travel_edit)
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
        per_folder = True
    if backend == "cloud" and per_folder:
        raise typer.BadParameter("Per-folder shortlists require an offline mode.")
    if backend == "cloud" and (group_similar or keepers or check_blind):
        raise typer.BadParameter("Grouping and keeper checks require a local mode.")
    if keepers and check_blind:
        raise typer.BadParameter("Choose --keepers or --check-blind.")
    if compare_edits and not (keepers or check_blind):
        raise typer.BadParameter(
            "--compare-edits requires --keepers, --check-blind or --travel-edit."
        )
    if test_summary is not None:
        if not (keepers or check_blind):
            raise typer.BadParameter(
                "--test-summary requires --keepers or --check-blind."
            )
        if test_summary.suffix.lower() != ".txt" or not test_summary.parent.is_dir():
            raise typer.BadParameter("Choose a .txt file in an existing folder.")
        if test_summary.exists() or test_summary.is_symlink():
            raise typer.BadParameter("Choose a new file for the summary.")
        if any(
            contains_directory(root, test_summary)
            for root in (input_dir, keepers, output_dir)
            if root
        ):
            raise typer.BadParameter(
                "Save the summary outside input, keeper and output folders."
            )
    if contains_directory(output_dir, input_dir):
        raise typer.BadParameter("Output cannot be the input folder or its parent.")
    if keepers:
        try:
            check_separate_folders(input_dir, keepers, output_dir)
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
    if backend in ("quick", "local") and criteria not in CRITERIA:
        raise typer.BadParameter(
            "Choose standout, quality or portfolio for local triage."
        )
    if passes not in (1, 2):
        typer.echo("Error: --passes must be 1 or 2.")
        raise typer.Exit(code=1)

    # Check output directory
    if output_dir.exists() and not overwrite:
        typer.echo(
            f"Error: Output directory {output_dir} exists. Use --overwrite to replace."
        )
        raise typer.Exit(code=1)

    # Discover images
    typer.echo(f"Scanning {input_dir} for images...")
    # A previous shortlist may sort ahead of the originals. Never select one of
    # its links as the source for replacement when refreshing a nested output.
    nested = output_dir.is_dir() and contains_directory(input_dir, output_dir)
    try:
        if keepers is not None or check_blind:
            check_test_output(output_dir)
        discovered = discover_images(
            input_dir,
            DEFAULT_EXTENSIONS,
            strict=per_folder or keepers is not None or check_blind,
            exclude=output_dir if nested else None,
        )
        images = unique_photos(discovered, separate_folders=per_folder)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from exc

    if not images:
        if keepers is not None or check_blind:
            raise typer.BadParameter("A keeper test requires a collection of photos.")
        typer.echo("No images found.")
        raise typer.Exit(code=0)

    typer.echo(f"Found {len(images)} images.")

    try:
        scopes = collections(images, top, per_folder=per_folder)
        target_count = sum(scope.target for scope in scopes)
    except ValueError as e:
        typer.echo(f"Error: Invalid --top value '{top}': {e}")
        raise typer.Exit(code=1)

    target_share = _test_percent(target_count / len(images))
    typer.echo(f"Target: {target_count} photos ({target_share})")
    typer.echo(f"Criteria: {criteria}")
    if aesthetic_weight is not None:
        typer.echo(f"Aesthetic weight: {aesthetic_weight}%")
    typer.echo(f"Backend: {backend}")
    if per_folder:
        typer.echo(
            f"Separate budgets for {len(scopes)} folders. No transfers between folders."
        )
        if target_count == 0 and keepers is None and not check_blind:
            raise typer.BadParameter(
                "No folder has a review slot. Choose a larger --top value."
            )
    reports = []
    comparisons = []
    reference = None
    other_edits = None
    primary = None
    cache = Cache()
    try:
        if backend == "cloud":
            coarse = (len(images) + 399) // 400
            fine = (
                (min(len(images), int(target_count * 2.5)) + 15) // 16
                if passes == 2
                else 0
            )
            typer.echo(
                f"Estimated {(coarse + fine) * 2} API calls. Provider charges apply."
            )
            with TriageSelector() as selector:
                result = selector.run_triage(
                    image_paths=[image.file_path for image in images],
                    target=top,
                    criteria=criteria,
                    passes=passes,
                )
        else:
            reference = reference_for(images, cache, folder=keepers, sealed=check_blind)
            strongest = (
                read_strongest(keepers, images, reference)
                if keepers and reference
                else None
            )
            if travel_edit is not None:
                travel.validate_trips(images, reference or [], strongest=strongest)
                typer.echo(f"Travel test against {keepers.name}")
                if travel_edit == "all":
                    other_edits = travel.OtherEdits.load(input_dir, keepers, images)

            if saved_only:
                typer.echo("Using saved reviews only. No models will run.")

            def progress(i: int, n: int) -> None:
                if saved_only:
                    if backend in QWEN_VISION_MODES and i % len(images) == 0:
                        label = VISUAL_PASS_NAMES[i // len(images)]
                        typer.echo(f"{label} · Reading saved reviews")
                    return
                if backend in QWEN_VISION_MODES:
                    label = VISUAL_PASS_NAMES[i // len(images)]
                    typer.echo(
                        f"{label} · Reviewing {i % len(images) + 1}/{len(images)}"
                    )
                else:
                    typer.echo(f"Reviewing {i + 1}/{n}")

            if backend in KEEPER_MODES:
                if backend in QWEN_VISION_MODES and not saved_only:
                    from photo_score.inference.local.qwen_vision import (
                        QwenVisionManager,
                    )
                    from photo_score.inference.local.scene_models import (
                        SceneModelsManager,
                    )
                    from photo_score.inference.local.siglip import SiglipManager

                    check_visual_cache(
                        images,
                        cache,
                        has_siglip=SiglipManager().is_model_available(),
                        has_qwen=QwenVisionManager().is_model_available(),
                        has_scene_models=backend not in SCENE_MODES
                        or SceneModelsManager().is_model_available(),
                        joint=backend == "apple-five",
                        per_folder=per_folder,
                    )
                ratings, hits = keeper_ratings(
                    images,
                    cache,
                    mode=backend,
                    saved_only=saved_only,
                    progress=progress,
                    per_folder=per_folder,
                )
            else:
                from photo_score.inference.local.qwen_client import QwenLocalClient

                scored = cached_reviews(
                    images,
                    cache,
                    QwenLocalClient if backend == "local" else QuickClient,
                    required=saved_only,
                )
                if scored is None:
                    with create_inference_client(backend=backend) as client:
                        pipeline = ScoringPipeline(get_default_config(), cache, client)
                        ratings = review_ratings(
                            images,
                            pipeline,
                            criteria,
                            aesthetic_weight=aesthetic_weight,
                            progress=progress,
                            note=lambda message: typer.echo(message, err=True),
                        )
                    hits = pipeline.hits
                else:
                    hits = len(scored)
                    ratings = ratings_from_reviews(scored, criteria, aesthetic_weight)
            shortlists = rank_collections(
                scopes, ratings, cache, group_similar=group_similar
            )
            primary = trial_hash(shortlists, method, label, group_similar)
            chosen = [photo for row in shortlists for photo in row.picks]
            if compare_similar:
                # Fail before creating any links if a requested comparison is unavailable.
                for row in shortlists:
                    pairs = compare_picks(
                        row.picks, cache, mode=backend, saved_only=saved_only
                    )
                    comparisons.append((row.scope.name, row.picks, pairs))
            for record in images:
                if record.image_id not in ratings:
                    typer.echo(f"Could not score: {record.relative_path}", err=True)
            if not chosen and reference is None:
                raise InferenceError("No photos could be reviewed.")
            typer.echo(f"Cached reviews: {hits}")
            if group_similar:
                count = sum(len(row.ranking.groups) for row in shortlists)
                typer.echo(f"Groups of similar photos: {count}")
            if reference is not None:
                keys = set(reference)
                reports = [
                    (
                        row.scope,
                        row.evaluate(
                            keys, strongest=strongest, other_edits=other_edits
                        ),
                    )
                    for row in shortlists
                ]
            elif per_folder:
                for row in shortlists:
                    typer.echo(
                        f"Folder {row.scope.name}: {len(row.picks)}/{len(row.scope.records)}"
                    )
            result = TriageResult(
                total_input=len(images),
                pass1_survivors=len(ratings),
                final_selected=len(chosen),
                selected_paths=[item.file_path for item in chosen],
                grids_processed=0,
                api_calls=0,
            )
    except InferenceError as e:
        typer.echo(f"Error during triage: {e}", err=True)
        raise typer.Exit(code=1) from e
    except Exception as e:
        logger.exception("Triage failed")
        typer.echo(f"Error during triage: {e}")
        raise typer.Exit(code=1)

    issue = None

    def record_exposure() -> None:
        nonlocal issue
        issue = cache.record_ranking(
            collection_id(images),
            reference,
            image_ids=(r.image_id for r in images),
            primary_hash=primary,
        )

    if result.selected_paths:
        try:
            if reports:
                check_test_output(output_dir)
            for record in images:
                record.require_current()
            created = create_selection_folder(
                result.selected_paths,
                output_dir,
                overwrite=overwrite,
                on_first_link=record_exposure,
            )
        except (OSError, ValueError, PhotoChangedError) as exc:
            typer.echo(f"Could not export the complete shortlist: {exc}", err=True)
            raise typer.Exit(1) from exc
        typer.echo("")
        typer.echo("Triage complete!")
        typer.echo(f"  Input photos: {result.total_input}")
        if backend == "cloud":
            typer.echo(f"  Pass 1 survivors: {result.pass1_survivors}")
        else:
            typer.echo(f"  Scored: {result.pass1_survivors}")
        typer.echo(f"  Final selected: {result.final_selected}")
        typer.echo(f"  Grids processed: {result.grids_processed}")
        typer.echo(f"  API calls: {result.api_calls}")
        typer.echo(f"  Output: {output_dir} ({created} symlinks)")
        for folder, picks, pairs in comparisons:
            _print_similar(picks, pairs, folder if per_folder else None)
    else:
        if reports:
            record_exposure()
        typer.echo("No photos selected. No output was written.")

    if reports:
        # A fresh export of the same shortlist cannot erase additional
        # frames the photographer already opened in the desktop test.
        initial = set(result.selected_paths)
        extras = cache.reviewed_extras(
            collection_id(images),
            primary,
            (r.image_id for r in images if r.file_path not in initial),
        )
        if issue == "ranking":
            typer.echo(
                "Exploratory comparison. The first test used a different ranking, "
                "grouping or budget, or the rankings were compared first. "
                "Check this setup on a new collection."
            )
        elif issue:
            typer.echo(_LATE_REFERENCE)
        met = 0
        for index, (scope, report) in enumerate(reports):
            if per_folder:
                typer.echo(f"\nFolder {scope.name} · {len(scope.records)} photos")
            extra = sum(r.image_id in extras for r in scope.records)
            if report.passed and report.reviewed + extra <= report.budget:
                met += 1
            _print_keeper_report(report, scope.records, issue, extra)
            if compare_edits and report.keeper_count:
                _print_equal_edits(
                    report, scope.records, shortlists[index].ranking.ordered, strongest
                )
        if per_folder:
            from photo_score.triage.summary import folder_matches

            if not issue:
                unknown = sum(report.passed is None for _, report in reports)
                typer.echo(
                    f"Folders meeting both targets: {met}/{len(reports)}. Unmeasured: {unknown}."
                )
            totals = folder_matches([report for _, report in reports])
            if totals:
                typer.echo(totals)
        if test_summary is not None:
            from photo_score.triage.summary import SummaryGroup, keeper_summary

            shown = {r.image_id for r in chosen}
            summary = keeper_summary(
                [
                    SummaryGroup(
                        target=scope.target,
                        eligible=[
                            r.image_id for r in scope.records if r.image_id not in shown
                        ],
                        report=report,
                    )
                    for scope, report in reports
                ],
                mode=method,
                criteria=label,
                grouped=group_similar,
                per_folder=per_folder,
                blind=check_blind,
                issue=issue,
                extras=extras,
            )
            try:
                with test_summary.open("x", encoding="utf-8") as file:
                    file.write(summary)
            except OSError as exc:
                typer.echo(f"Could not save the test summary: {exc}", err=True)
                raise typer.Exit(1) from exc
            typer.echo("Saved keeper test summary.")


def _print_similar(
    picks: list[ImageRecord], pairs: list[tuple[str, str]], folder: str | None
) -> None:
    """Keep local paths out of exported keeper test summaries."""

    def safe(text: str) -> str:
        return text if text.isprintable() else repr(text)

    heading = "Possible repeats" + (f" · {safe(folder)}" if folder else "")
    if len(picks) < 2:
        typer.echo(f"{heading} · Fewer than two picks to compare.")
        return
    if not pairs:
        typer.echo(f"{heading} · None flagged. Some may be missed.")
        return
    typer.echo(f"{heading} · {len(pairs)} · All picks kept")
    labels = {
        photo.image_id: f"Rank {i} · {safe(photo.relative_path)}"
        for i, photo in enumerate(picks, 1)
    }
    for a, b in pairs:
        typer.echo(f"  {labels[a]}  ↔  {labels[b]}")


def _print_equal_edits(
    report: KeeperReport,
    images: list[ImageRecord],
    ranked: list[ImageRecord],
    strongest: set[str] | None,
) -> None:
    """Keep local paths out of the shareable summary and the selection itself."""
    keepers = set(report.keeper_ranks)
    opening = keepers.intersection(strongest or ())
    by_id = {photo.image_id: photo.relative_path for photo in images}
    if report.other_edits:
        for key in report.other_edits.unanimous_ids:
            by_id[key] += " · All three AI edits"
    for edit in [opening, keepers] if opening and opening != keepers else [keepers]:
        size = len(edit)
        if size > len(ranked):
            typer.echo(f"Top {size} comparison unavailable. Only {len(ranked)} scored.")
            continue
        top = {photo.image_id: i for i, photo in enumerate(ranked[:size], 1)}
        typer.echo(
            f"Compare edits · Top {size} · {len(edit.intersection(top))}/{size} shared"
        )
        for key, rank in top.items():
            label = "Shared" if key in edit else "App only"
            typer.echo(f"  Rank {rank} · {label} · {by_id[key]}")
        for key in sorted(
            edit.difference(top),
            key=lambda k: (report.keeper_ranks[k] or len(images) + 1, k),
        ):
            rank = report.keeper_ranks[key]
            where = f"Rank {rank}" if rank is not None else "Unscored"
            typer.echo(f"  {where} · Reference only · {by_id[key]}")


def _print_keeper_report(
    report: KeeperReport, images: list[ImageRecord], issue: str | None, extra: int = 0
) -> None:
    reviewed = report.reviewed + extra
    if extra:
        typer.echo(
            f"Review including {extra} extra {'photo' if extra == 1 else 'photos'} "
            f"opened in the desktop test: {reviewed}/{report.total_input} "
            f"({_test_percent(reviewed / report.total_input)})."
        )
    if not report.keeper_count:
        typer.echo(
            f"No keepers in this folder. Recall unmeasured. "
            f"Reviewed {reviewed}/{report.total_input}. Unscored: {report.unscored}."
        )
        return
    precision = _test_percent(report.precision)
    typer.echo(
        f"Keeper recall: {report.hits}/{report.keeper_count} "
        f"({_test_percent(report.recall)}) in {report.reviewed}/{report.total_input} "
        f"photos ({_test_percent(report.review_fraction)}). Precision: {precision}."
    )
    if report.same_size_hits is not None:
        typer.echo(
            f"Equal-size overlap: {report.same_size_hits}/{report.keeper_count} "
            f"in the top {report.keeper_count}."
        )
    from photo_score.triage.summary import edit_matches, opening_matches

    if report.strongest:
        typer.echo(opening_matches([report]))
    if edits := edit_matches([report]):
        typer.echo(edits)
    verdict = "met" if report.passed else "missed"
    if issue:
        verdict = "exploratory"
    elif not report.feasible:
        verdict = "infeasible at this keeper count"
    elif reviewed > report.budget:
        verdict = "over budget"
    typer.echo(
        f"90% recall within 30% review: {verdict}. "
        f"Target requires at least {report.needed_hits} "
        f"{'keeper' if report.needed_hits == 1 else 'keepers'} in at most "
        f"{report.budget} {'photo' if report.budget == 1 else 'photos'}. "
        f"Photos needed for 90%: {report.min_review_for_90 or 'unreachable'}. "
        f"Unscored: {report.unscored}."
    )
    by_id = {record.image_id: record for record in images}
    if effect := report.grouping:
        typer.echo(
            f"Burst grouping replaced {effect.replaced} of {report.reviewed} photos. "
            f"Keepers gained: {len(effect.gained)}. Lost: {len(effect.lost)}."
        )
        for label, changed in (("Gained", effect.gained), ("Lost", effect.lost)):
            for key, before in changed.items():
                typer.echo(
                    f"  {label} keeper (rank {before} to {report.keeper_ranks[key]}): "
                    f"{by_id[key].relative_path}"
                )
    for key in report.missed_ids:
        rank = report.keeper_ranks[key]
        position = f"rank {rank}" if rank else "unscored"
        typer.echo(f"Missed keeper: {by_id[key].relative_path} ({position})")


_LATE_REFERENCE = (
    "Exploratory comparison. The first picks differed, or some photos were "
    "already scored or ranked on this device. Choose keepers before viewing "
    "suggestions, including in overlapping folders."
)


@app.command()
def compare(
    input_dir: Annotated[
        Path, typer.Option("--input", "-i", exists=True, file_okay=False)
    ],
    keepers: Annotated[
        Path | None,
        typer.Option("--keepers", file_okay=False, help="Folder of original picks."),
    ] = None,
    check_blind: Annotated[
        bool, typer.Option("--check-blind", help="Use the sealed desktop review.")
    ] = False,
    top: Annotated[
        str | None,
        typer.Option(
            "--top",
            help="Compare at this triage size, e.g. 5% or 8 photos. Defaults to the strict 30% limit.",
        ),
    ] = None,
    against: Annotated[
        str | None,
        typer.Option(
            "--against",
            help="Show keepers gained and lost versus a saved ranking, e.g. 'Apple Vision'.",
        ),
    ] = None,
    aesthetic_weight: Annotated[
        int | None,
        typer.Option(
            "--aesthetic-weight",
            min=0,
            max=100,
            help="Include the desktop library mix as a reference using complete cached reviews.",
        ),
    ] = None,
    backend: Annotated[
        str | None,
        typer.Option(
            "--backend",
            help="Library scores to compare, quick or local Qwen. Defaults to quick with --aesthetic-weight.",
        ),
    ] = None,
    per_folder: Annotated[
        bool,
        typer.Option("--per-folder", help="Compare each containing folder separately."),
    ] = False,
    folder: Annotated[
        str | None,
        typer.Option(
            "--folder",
            help="Compare just one relative folder, e.g. 'Day 1' or '.' for top-level photos.",
        ),
    ] = None,
    include_builtins: Annotated[
        bool,
        typer.Option(
            "--include-builtins",
            help="Fill missing Quick and supported Apple Vision ratings offline first.",
        ),
    ] = False,
    include_curator: Annotated[
        bool,
        typer.Option(
            "--include-curator",
            help="Fill missing ratings with an installed Curator model.",
        ),
    ] = False,
    include_qwen: Annotated[
        bool,
        typer.Option(
            "--include-qwen",
            help="Fill missing reviews with an installed Qwen model. Can take hours.",
        ),
    ] = False,
    group_similar: Annotated[
        bool,
        typer.Option(
            "--group-similar", help="Show one per burst first in each ranking."
        ),
    ] = False,
    csv_output: Annotated[
        bool,
        typer.Option(
            "--csv", help="Print aggregate counts as CSV without paths or IDs."
        ),
    ] = False,
    keeper_ranks: Annotated[
        bool,
        typer.Option(
            "--keeper-ranks",
            help="List each keeper's relative path and rank by method.",
        ),
    ] = False,
) -> None:
    """Compare saved rankings against the same picks. Uses only cache by default."""
    from photo_score.triage.collections import collections
    from photo_score.triage.comparison import (
        comparison_details,
        comparison_methods,
        library_name,
        score_comparison,
    )
    from photo_score.triage.local import unique_photos
    from photo_score.triage.reference import (
        check_separate_folders,
        reference_for,
    )

    if bool(keepers) == check_blind:
        raise typer.BadParameter("Choose either --keepers or --check-blind.")
    if csv_output and keeper_ranks:
        raise typer.BadParameter("Use --keeper-ranks separately from --csv.")
    if csv_output and (top is not None or against is not None):
        raise typer.BadParameter(
            "CSV includes fixed 5%, 10%, 20% and 30% budgets. Use --top and --against in the text view."
        )
    if backend is not None or aesthetic_weight is not None:
        if backend is None:
            backend = "quick"
        if backend not in ("quick", "local"):
            raise typer.BadParameter("Choose quick or local for the library scores.")
        if aesthetic_weight is None:
            aesthetic_weight = 60
        if not csv_output and against is None:
            against = library_name(backend, aesthetic_weight)
    try:
        if keepers:
            check_separate_folders(input_dir, keepers)
        split = per_folder or folder is not None
        records = unique_photos(
            discover_images(input_dir, strict=True), separate_folders=split
        )
        scopes = collections(
            records, top if top is not None else "30%", per_folder=split
        )
        if folder is not None:
            scopes = [scope for scope in scopes if scope.name == str(Path(folder))]
            if not scopes or not folder.strip():
                raise ValueError("Choose a relative folder containing original photos.")
        if csv_output and len(scopes) > 1:
            raise ValueError("Use --folder to export one comparison CSV per folder.")
        cache = Cache()
        reference = reference_for(records, cache, folder=keepers, sealed=check_blind)
        keeper_ids = set(reference)
        chosen = [r for scope in scopes for r in scope.records]
        if not any(r.image_id in keeper_ids for r in chosen):
            raise ValueError("No keepers in this folder. Recall unmeasured.")
        for method in comparison_methods(
            include_builtins=include_builtins,
            include_curator=include_curator,
            include_qwen=include_qwen,
        ):
            typer.echo(f"Checking {method} offline…", err=True)
            skipped = score_comparison(method, chosen, cache)
            if skipped:
                typer.echo(
                    f"{method} incomplete. Missing {skipped} of {len(chosen)} reviews.",
                    err=True,
                )
        comparisons = []
        for scope in scopes:
            ids = scope.keepers(keeper_ids)
            library = None
            if ids and backend and aesthetic_weight is not None:
                library = _cached_library_order(
                    scope.records, cache, backend, aesthetic_weight, group_similar
                )
            details = (
                comparison_details(
                    scope.records,
                    ids,
                    cache,
                    group_similar=group_similar,
                    primary_order=library,
                    library_snapshot=library is not None,
                )
                if ids
                else None
            )
            if details and details.rows and against is not None:
                methods = [row.method for row in details.rows]
                if against not in methods:
                    raise ValueError(
                        f"Choose a complete saved ranking for --against from {', '.join(methods)}."
                    )
            comparisons.append((scope, len(ids), details))
    except (OSError, ValueError, PhotoChangedError, InferenceError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    if not any(details and details.rows for _, _, details in comparisons):
        typer.echo(
            "No complete saved reviews. Run offline triage on this folder first.",
            err=True,
        )
        raise typer.Exit(1)
    exploratory = (
        cache.record_ranking(
            collection_id(records), reference, image_ids=(r.image_id for r in records)
        )
        is not None
    )
    if exploratory and not csv_output:
        typer.echo(_LATE_REFERENCE)
    for scope, n, details in comparisons:
        if split and not csv_output:
            typer.echo(f"\nFolder: {scope.name}")
        if details is None:
            typer.echo("No keepers in this folder. Recall unmeasured.")
        elif not details.rows:
            typer.echo("No complete saved reviews for this folder.")
        else:
            _print_comparison(
                scope.records,
                n,
                details,
                group_similar=group_similar,
                exploratory=exploratory,
                csv_output=csv_output,
                keeper_ranks=keeper_ranks,
                cutoff=scope.target
                if top is not None
                else len(scope.records) * 3 // 10,
                against=against,
            )


def _cached_library_order(
    records: list[ImageRecord],
    cache: Cache,
    backend: str,
    weight: int,
    group_similar: bool,
) -> tuple[str, list[str]]:
    """Rebuild the library snapshot using the same offline path as triage."""
    from photo_score.inference.local.qwen_client import QwenLocalClient
    from photo_score.triage.comparison import cached_reviews, library_name
    from photo_score.triage.local import ratings_from_reviews
    from photo_score.triage.selection import rank_photos

    client = QuickClient if backend == "quick" else QwenLocalClient
    reviews = cached_reviews(records, cache, client)
    if reviews is None:
        option = "--include-builtins" if backend == "quick" else "--include-qwen"
        raise ValueError(
            f"Incomplete {backend} library scores. Run triage or add {option}."
        )
    scores = ratings_from_reviews(reviews, "portfolio", weight)
    selection = rank_photos(records, scores, cache, group_similar=group_similar)
    return library_name(backend, weight), [
        photo.image_id for photo in selection.ordered
    ]


def _print_comparison(
    records: list[ImageRecord],
    n: int,
    details: ComparisonDetails,
    *,
    group_similar: bool,
    exploratory: bool,
    csv_output: bool,
    keeper_ranks: bool,
    cutoff: int,
    against: str | None,
) -> None:
    total = len(records)
    rows, positions, combined = details
    five, ten, twenty, thirty = total // 20, total // 10, total // 5, total * 3 // 10
    label = "30%" if cutoff == thirty else f"rank {cutoff}"

    def found_by(method: str, size: int) -> set[str]:
        return {key for key, ranks in positions.items() if ranks[method] <= size}

    if csv_output:
        import csv
        import sys

        writer = csv.writer(sys.stdout, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(
            [
                "total_input",
                "keeper_count",
                "group_similar",
                "exploratory",
                "budget_at_10",
                "budget_at_20",
                "budget_at_30",
                *rows[0].model_dump(),
                "budget_at_5",
                "hits_at_5",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    total,
                    n,
                    int(group_similar),
                    int(exploratory),
                    ten,
                    twenty,
                    thirty,
                    *row.model_dump().values(),
                    five,
                    len(found_by(row.method, five)),
                ]
            )
        return
    typer.echo(
        f"{total} distinct photos, {n} keepers. Complete saved reviews only. "
        f"Grouping {'on' if group_similar else 'off'}."
    )
    typer.echo(
        f"Fixed budgets of {five}, {ten}, {twenty} and {thirty} photos. "
        f"Comparing the first {cutoff} {'photo' if cutoff == 1 else 'photos'} per ranking."
    )
    reference = found_by(against, cutoff) if against else set()
    if against:
        typer.echo(f"Keepers gained / lost compared with {against}.")
    width = max(26, max(len(row.method) for row in rows))
    header = (
        f"{'Ranking':{width}} {'5%':>5} {'10%':>5} {'20%':>5} {'30%':>5}"
        f" {'Found':>9} {'Recall':>8} {'To 90%':>8}"
    )
    typer.echo(header + ("   Gained / lost" if against else ""))
    for r in rows:
        hits = found_by(r.method, cutoff)
        fraction = f"{len(hits)}/{n}"
        change = ""
        if against:
            change = (
                "   Reference"
                if r.method == against
                else f"   +{len(hits - reference)} / -{len(reference - hits)}"
            )
        typer.echo(
            f"{r.method:{width}} {len(found_by(r.method, five)):5}"
            f" {r.hits_at_10:5} {r.hits_at_20:5} {r.hits_at_30:5}"
            f" {fraction:>9} {_test_percent(len(hits) / n):>8} {r.min_review_for_90:8}{change}"
        )
    if combined and cutoff == thirty:
        typer.echo(
            f"Combining all {len(rows)} lists at 30% would show "
            f"{combined.reviewed}/{total} photos (budget {thirty}) "
            f"and find {combined.hits}/{n} keepers. "
            f"{len(combined.missed_ids)} would still be missed."
        )
    if keeper_ranks:
        import json

        typer.echo(
            f"Keeper ranks (first {cutoff} {'photo' if cutoff == 1 else 'photos'} at {label}, best rank 1)"
        )
        for record in records:
            ranks = positions.get(record.image_id)
            if ranks:
                name = json.dumps(record.relative_path, ensure_ascii=False)
                found = sum(rank <= cutoff for rank in ranks.values())
                typer.echo(f"{name} · {found} of {len(ranks)} rankings at {label}")
                for method, rank in sorted(ranks.items(), key=lambda item: item[1]):
                    typer.echo(f"  {rank:6}  {method}")


@app.command()
def hardware() -> None:
    """Detect hardware capabilities for local inference."""
    from photo_score.inference.local.hardware import detect_capabilities

    caps = detect_capabilities()
    typer.echo("Hardware Detection:")
    typer.echo(f"  CUDA available: {caps.has_cuda}")
    typer.echo(f"  MPS available:  {caps.has_mps}")
    if caps.cuda_vram_gb is not None:
        typer.echo(f"  CUDA VRAM:      {caps.cuda_vram_gb:.1f} GB")
    typer.echo(f"  Selected device: {caps.device}")
    typer.echo(f"  Local AI packages available: {caps.can_run_local}")


@app.command("models")
def models_cmd(
    action: Annotated[
        str,
        typer.Argument(help="Action: 'list', 'download', or 'delete'."),
    ],
    curator: Annotated[
        bool, typer.Option("--curator", help="Manage Curator weights instead of Qwen.")
    ] = False,
    siglip: Annotated[
        bool,
        typer.Option("--siglip", help="Manage SigLIP weights for the travel editor."),
    ] = False,
    qwen_vision: Annotated[
        bool,
        typer.Option(
            "--qwen-vision", help="Manage the additional image model for SigLIP + Qwen."
        ),
    ] = False,
    scene_models: Annotated[
        bool,
        typer.Option(
            "--scene-models",
            help="Manage both additional image models for scene coverage.",
        ),
    ] = False,
) -> None:
    """Manage local inference models."""
    from photo_score.inference.local.curator import TOTAL_BYTES, CuratorManager
    from photo_score.inference.local.model_manager import ModelManager
    from photo_score.inference.local.qwen_vision import (
        CHECKPOINT as QWEN_CHECKPOINT,
        QwenVisionManager,
    )
    from photo_score.inference.local.scene_models import (
        CHECKPOINTS,
        SceneModelsManager,
    )
    from photo_score.inference.local.siglip import CHECKPOINT, SiglipManager, supported

    if sum((curator, siglip, qwen_vision, scene_models)) > 1:
        raise typer.BadParameter(
            "Choose either --curator, --siglip, --qwen-vision or --scene-models."
        )
    editors = {
        "Curator": (curator, CuratorManager, TOTAL_BYTES),
        "SigLIP": (siglip, SiglipManager, CHECKPOINT.size),
        "Qwen Vision": (qwen_vision, QwenVisionManager, QWEN_CHECKPOINT.size),
        "Scene models": (
            scene_models,
            SceneModelsManager,
            sum(item.size for item in CHECKPOINTS),
        ),
    }
    selected = next(
        (name for name, (enabled, _, _) in editors.items() if enabled), None
    )
    manager = editors[selected][1]() if selected else ModelManager()

    if action == "list":
        models_list = [] if selected else manager.list_models()
        installed = bool(models_list)
        for name, (_, factory, size) in editors.items():
            if selected and name != selected:
                continue
            engine = factory()
            if engine.is_model_available():
                installed = True
                typer.echo(f"  {name} ({size / 1e6:.0f} MB) - {engine.path}")
        if not installed:
            typer.echo("No local models downloaded.")
            typer.echo(
                "Run photo-score models download with --curator, --siglip, --qwen-vision, --scene-models or no flag for Qwen."
            )
        for m in models_list:
            typer.echo(f"  {m.model_id} ({m.size_gb:.1f} GB) - {m.path}")
    elif action == "download":
        if not selected and manager.is_model_available():
            typer.echo("Model already downloaded.")
            return
        if siglip or qwen_vision or scene_models:
            if not supported():
                verb = "require" if scene_models else "requires"
                raise typer.BadParameter(
                    f"{selected} {verb} native Apple silicon and macOS 15 or later."
                )
            typer.echo(
                f"Installing {selected} ({editors[selected][2] / 1e9:.2f} GB)..."
            )
        elif curator:
            typer.echo(f"Installing Curator ({TOTAL_BYTES / 1e6:.0f} MB)...")
        else:
            typer.echo(f"Downloading {manager.model_id} (about 4 GB)...")
        try:
            path = manager.download_model()
        except ImportError as exc:
            typer.echo("Run uv run --extra local photo-score models download", err=True)
            raise typer.Exit(1) from exc
        except Exception as exc:
            typer.echo(f"Model download failed: {exc}", err=True)
            raise typer.Exit(1) from exc
        typer.echo(f"Model downloaded to: {path}")
    elif action == "delete":
        if not manager.path.exists():
            typer.echo("No model to delete.")
            return
        manager.delete_model()
        typer.echo("Model deleted.")
    else:
        typer.echo(f"Unknown action: {action}. Use 'list', 'download', or 'delete'.")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
