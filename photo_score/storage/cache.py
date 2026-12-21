"""SQLite cache for inference results and attributes."""

import hashlib
import json
import os
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from pydantic import ValidationError

from photo_score.storage.models import (
    NormalizedAttributes,
    RawInferenceResult,
    ImageMetadata,
)

DEFAULT_CACHE_DIR = Path.home() / ".photo_score"
DEFAULT_CACHE_DB = DEFAULT_CACHE_DIR / "cache.db"
TestIssue = Literal["reference", "ranking"]

# Only pre-versioning rows use this historic identity. Never attribute old
# reviews to a newer model or sync them as newly generated reviews.
_LEGACY_MODEL_NAME = "anthropic/claude-3.5-sonnet"
_LEGACY_MODEL_VERSION = "cloud-v1"


def _reference_hash(keeper_ids: list[str] | None) -> str | None:
    if not keeper_ids:
        return None
    return hashlib.sha256("\n".join(sorted(keeper_ids)).encode()).hexdigest()


def _exposure_keys(image_ids: Iterable[str]) -> list[bytes]:
    # Keep one local digest per distinct photo. No paths, timestamps, ranks,
    # group memberships or links to the answer keys.
    return [hashlib.sha256(i.encode()).digest() for i in set(image_ids)]


def _record_exposures(conn: sqlite3.Connection, keys: list[bytes]) -> None:
    conn.executemany(
        "INSERT OR IGNORE INTO keeper_exposures VALUES (?)",
        ((key,) for key in keys),
    )


def _any_exposed(conn: sqlite3.Connection, keys: list[bytes]) -> bool:
    for start in range(0, len(keys), 500):
        batch = keys[start : start + 500]
        placeholders = ",".join("?" for _ in batch)
        if conn.execute(
            f"SELECT 1 FROM keeper_exposures WHERE digest IN ({placeholders}) LIMIT 1",
            batch,
        ).fetchone():
            return True
    return False


def _first_reference(
    conn: sqlite3.Connection, collection_id: str, digest: str | None, keys: list[bytes]
) -> None:
    # Insert first to serialize concurrent sealing and scoring. An existing
    # reference stays valid even when another folder later reuses a photo.
    inserted = conn.execute(
        "INSERT OR IGNORE INTO keeper_baselines VALUES (?, ?)", (collection_id, digest)
    )
    if inserted.rowcount and digest and _any_exposed(conn, keys):
        conn.execute(
            "UPDATE keeper_baselines SET reference_hash = NULL WHERE collection_id = ?",
            (collection_id,),
        )


def _metadata_from_row(row: sqlite3.Row) -> ImageMetadata:
    """Keep valid fields even if one optional value is unreadable.

    An existing row with damaged EXIF still counts as a cache hit. Returning
    None here could trigger a new metadata request for an already rated photo.
    """
    fields = {name: row[name] for name in ImageMetadata.model_fields}
    try:
        return ImageMetadata.model_validate(fields)
    except ValidationError as exc:
        for error in exc.errors(include_input=False):
            fields.pop(error["loc"][0], None)
        return ImageMetadata.model_validate(fields)


class Cache:
    """SQLite-based cache for inference results and normalized attributes."""

    def __init__(self, db_path: Path | None = None):
        """Initialize cache.

        Args:
            db_path: Path to SQLite database. Defaults to ~/.photo_score/cache.db
        """
        if db_path is None:
            db_path = DEFAULT_CACHE_DB

        self.db_path = db_path
        self._ensure_dir()
        self._init_schema()
        self._migrate_schema()

    def get_stats(self) -> dict[str, int]:
        """Count cached sets of measurements across all model revisions."""
        with sqlite3.connect(self.db_path) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM normalized_attributes"
            ).fetchone()[0]
        return {"total_entries": count, "cache_size_bytes": self.db_path.stat().st_size}

    def save_keepers(
        self,
        collection_id: str,
        keeper_ids: list[str],
        *,
        image_ids: Iterable[str] = (),
    ) -> None:
        """Seal personal decisions locally. Retrying the same write is safe."""
        encoded = json.dumps(sorted(keeper_ids))
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO keeper_tests VALUES (?, ?)",
                (collection_id, encoded),
            )
            row = conn.execute(
                "SELECT keeper_ids FROM keeper_tests WHERE collection_id = ?",
                (collection_id,),
            ).fetchone()
            if row[0] != encoded:
                raise ValueError("This collection already has a sealed keeper test.")
            # A reference sealed before any suggestions remains independent even
            # when the first run doesn't ask to see its test results.
            _first_reference(
                conn,
                collection_id,
                _reference_hash(keeper_ids),
                _exposure_keys([*keeper_ids, *image_ids]),
            )

    def get_keepers(self, collection_id: str) -> list[str] | None:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT keeper_ids FROM keeper_tests WHERE collection_id = ?",
                (collection_id,),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def has_baseline(
        self, collection_id: str, *, image_ids: Iterable[str] = ()
    ) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            return (
                conn.execute(
                    "SELECT 1 FROM keeper_baselines WHERE collection_id = ?",
                    (collection_id,),
                ).fetchone()
                is not None
            ) or _any_exposed(conn, _exposure_keys(image_ids))

    def record_scores(self, image_ids: Iterable[str]) -> None:
        """Record visible scores even when no collection was ranked."""
        keys = _exposure_keys(image_ids)
        if keys:
            with sqlite3.connect(self.db_path) as conn:
                _record_exposures(conn, keys)

    def record_ranking(
        self,
        collection_id: str,
        keeper_ids: list[str] | None,
        *,
        image_ids: Iterable[str],
        primary_hash: bytes | None = None,
    ) -> TestIssue | None:
        """Return why a result is exploratory, or None for an eligible test.

        The first reference, photo exposure and first primary ranking are kept
        separately. None of these tables supplies information to any ranking.
        """
        digest = _reference_hash(keeper_ids)
        keys = _exposure_keys(image_ids)
        with sqlite3.connect(self.db_path) as conn:
            _first_reference(conn, collection_id, digest, keys)
            _record_exposures(conn, keys)
            if digest is None and primary_hash is None:
                return None
            previous = conn.execute(
                "SELECT reference_hash FROM keeper_baselines WHERE collection_id = ?",
                (collection_id,),
            ).fetchone()
            if previous[0] is None:
                return "reference" if digest else None
            # Record the first setup in this same transaction. Comparing
            # rankings before picking a primary leaves no independent winner.
            conn.execute(
                "INSERT OR IGNORE INTO keeper_trials VALUES (?, ?)",
                (collection_id, primary_hash),
            )
            if digest is None:
                return None
            if previous[0] != digest:
                return "reference"
            if primary_hash is not None:
                first = conn.execute(
                    "SELECT primary_hash FROM keeper_trials WHERE collection_id = ?",
                    (collection_id,),
                ).fetchone()
                if first[0] != primary_hash:
                    return "ranking"
        return None

    def reviewed_extras(
        self,
        collection_id: str,
        primary_hash: bytes,
        eligible: Iterable[str],
        *,
        opened: Iterable[str] = (),
    ) -> set[str]:
        """Charge each extra once for an exact trial, even after a restart.

        Include the whole input, since unscored photos are absent from some
        rankings. Keep only a digest per opened photo. There are no paths,
        keeper labels, timestamps, or interaction histories to reconstruct.
        """
        photos = set(eligible)
        new = set(opened)
        if not new <= photos:
            raise ValueError(
                "Only photos outside the initial shortlist count as extras."
            )
        prefix = b"review-v1\0" + collection_id.encode() + b"\0" + primary_hash
        keys = {hashlib.sha256(prefix + key.encode()).digest(): key for key in photos}
        seen = set()
        with sqlite3.connect(self.db_path) as conn:
            if new:
                conn.executemany(
                    "INSERT OR IGNORE INTO keeper_extras VALUES (?)",
                    ((digest,) for digest, key in keys.items() if key in new),
                )
            digests = list(keys)
            for start in range(0, len(digests), 500):
                batch = digests[start : start + 500]
                marks = ",".join("?" for _ in batch)
                seen.update(
                    keys[digest]
                    for (digest,) in conn.execute(
                        f"SELECT digest FROM keeper_extras WHERE digest IN ({marks})",
                        batch,
                    )
                )
        return seen

    def _ensure_dir(self) -> None:
        """Keep the app's private choices, features and credentials owner-only."""
        folder = self.db_path.parent
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if (
            os.name != "posix"
            or self.db_path != DEFAULT_CACHE_DIR / "cache.db"
            or folder.is_symlink()
            or self.db_path.is_symlink()
        ):
            return
        # Older installs inherited a permissive umask. Avoid changing permissions
        # on custom cache directories, redirected paths or linked files.
        if folder.stat().st_mode & 0o077:
            folder.chmod(0o700)
        if not self.db_path.exists():
            self.db_path.touch(mode=0o600)
        info = self.db_path.stat()
        if info.st_nlink == 1 and info.st_mode & 0o077:
            self.db_path.chmod(0o600)

    def _init_schema(self) -> None:
        """Initialize database schema."""
        with sqlite3.connect(self.db_path) as conn:
            # Keep evaluation labels out of inference, score and sync queries.
            conn.execute("""
                CREATE TABLE IF NOT EXISTS keeper_tests (
                    collection_id TEXT PRIMARY KEY,
                    keeper_ids TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS keeper_baselines (
                    collection_id TEXT PRIMARY KEY,
                    reference_hash TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS keeper_trials (
                    collection_id TEXT PRIMARY KEY,
                    primary_hash BLOB
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS keeper_exposures (
                    digest BLOB PRIMARY KEY
                ) WITHOUT ROWID
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS keeper_extras (
                    digest BLOB PRIMARY KEY
                ) WITHOUT ROWID
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS inference_results (
                    image_id TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    raw_response TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (image_id, model_name, model_version)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS normalized_attributes (
                    image_id TEXT NOT NULL,
                    composition REAL NOT NULL,
                    subject_strength REAL NOT NULL,
                    visual_appeal REAL NOT NULL,
                    sharpness REAL NOT NULL,
                    exposure_balance REAL NOT NULL,
                    noise_level REAL NOT NULL,
                    model_name TEXT NOT NULL DEFAULT 'unknown',
                    model_version TEXT NOT NULL DEFAULT 'unknown',
                    scored_at TEXT,
                    synced_at TEXT,
                    PRIMARY KEY (image_id, model_name, model_version)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS image_metadata (
                    image_id TEXT NOT NULL,
                    model_name TEXT NOT NULL DEFAULT 'unknown',
                    date_taken TEXT,
                    latitude REAL,
                    longitude REAL,
                    description TEXT,
                    location_name TEXT,
                    location_country TEXT,
                    PRIMARY KEY (image_id, model_name)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS image_critique (
                    image_id TEXT PRIMARY KEY,
                    description TEXT,
                    explanation TEXT,
                    improvements TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            conn.commit()

    def _migrate_schema(self) -> None:
        """Migrate old schemas to current version."""
        with sqlite3.connect(self.db_path) as conn:
            # --- Migrate normalized_attributes ---
            cursor = conn.execute("PRAGMA table_info(normalized_attributes)")
            columns = {row[1]: row for row in cursor.fetchall()}

            # Add scored_at/synced_at if missing (v1 migration)
            if "scored_at" not in columns:
                conn.execute(
                    "ALTER TABLE normalized_attributes ADD COLUMN scored_at TEXT"
                )
            if "synced_at" not in columns:
                conn.execute(
                    "ALTER TABLE normalized_attributes ADD COLUMN synced_at TEXT"
                )

            # Check if PK is single-column (old schema: image_id TEXT PRIMARY KEY)
            # pk column index (5th element) > 0 means it's part of the PK
            pk_columns = [name for name, row in columns.items() if row[5] > 0]
            if pk_columns == ["image_id"]:
                # Old single-column PK — migrate to composite PK.
                # Only normalize rows that lack a real model identity (NULL or
                # 'unknown') to the canonical cloud pair.  Rows that already
                # carry an explicit model_name (e.g. google/gemini-*) are
                # preserved as-is; overwriting them would be data corruption.
                conn.execute(
                    """UPDATE normalized_attributes
                       SET model_name = ?, model_version = ?
                       WHERE model_name IS NULL
                          OR model_name = ''
                          OR model_name = 'unknown'""",
                    (_LEGACY_MODEL_NAME, _LEGACY_MODEL_VERSION),
                )
                # Rows with an explicit model_name but NULL/unknown version
                # get the version backfilled so the NOT NULL constraint holds.
                conn.execute(
                    """UPDATE normalized_attributes
                       SET model_version = 'unknown'
                       WHERE model_version IS NULL""",
                )
                conn.execute("""
                    CREATE TABLE normalized_attributes_new (
                        image_id TEXT NOT NULL,
                        composition REAL NOT NULL,
                        subject_strength REAL NOT NULL,
                        visual_appeal REAL NOT NULL,
                        sharpness REAL NOT NULL,
                        exposure_balance REAL NOT NULL,
                        noise_level REAL NOT NULL,
                        model_name TEXT NOT NULL DEFAULT 'unknown',
                        model_version TEXT NOT NULL DEFAULT 'unknown',
                        scored_at TEXT,
                        synced_at TEXT,
                        PRIMARY KEY (image_id, model_name, model_version)
                    )
                """)
                conn.execute("""
                    INSERT INTO normalized_attributes_new
                    SELECT image_id, composition, subject_strength, visual_appeal,
                           sharpness, exposure_balance, noise_level,
                           model_name, model_version, scored_at, synced_at
                    FROM normalized_attributes
                """)
                conn.execute("DROP TABLE normalized_attributes")
                conn.execute(
                    "ALTER TABLE normalized_attributes_new RENAME TO normalized_attributes"
                )

            # --- Migrate image_metadata ---
            cursor = conn.execute("PRAGMA table_info(image_metadata)")
            meta_columns = {row[1]: row for row in cursor.fetchall()}

            if "model_name" not in meta_columns:
                # Old schema without model_name — add column and migrate to composite PK.
                # Normalize to the canonical cloud identity (same as attributes).
                conn.execute("""
                    CREATE TABLE image_metadata_new (
                        image_id TEXT NOT NULL,
                        model_name TEXT NOT NULL DEFAULT 'unknown',
                        date_taken TEXT,
                        latitude REAL,
                        longitude REAL,
                        description TEXT,
                        location_name TEXT,
                        location_country TEXT,
                        PRIMARY KEY (image_id, model_name)
                    )
                """)
                conn.execute(
                    """
                    INSERT INTO image_metadata_new
                    (image_id, model_name, date_taken, latitude, longitude,
                     description, location_name, location_country)
                    SELECT image_id, ?, date_taken, latitude, longitude,
                           description, location_name, location_country
                    FROM image_metadata
                """,
                    (_LEGACY_MODEL_NAME,),
                )
                conn.execute("DROP TABLE image_metadata")
                conn.execute("ALTER TABLE image_metadata_new RENAME TO image_metadata")
            else:
                # model_name column exists — check if PK needs migration
                meta_pk_columns = [
                    name for name, row in meta_columns.items() if row[5] > 0
                ]
                if meta_pk_columns == ["image_id"]:
                    # Single-column PK with model_name column — migrate to composite PK.
                    # Only normalize NULL/empty/unknown rows; preserve explicit identities.
                    conn.execute(
                        """UPDATE image_metadata SET model_name = ?
                           WHERE model_name IS NULL
                              OR model_name = ''
                              OR model_name = 'unknown'""",
                        (_LEGACY_MODEL_NAME,),
                    )
                    conn.execute("""
                        CREATE TABLE image_metadata_new (
                            image_id TEXT NOT NULL,
                            model_name TEXT NOT NULL DEFAULT 'unknown',
                            date_taken TEXT,
                            latitude REAL,
                            longitude REAL,
                            description TEXT,
                            location_name TEXT,
                            location_country TEXT,
                            PRIMARY KEY (image_id, model_name)
                        )
                    """)
                    conn.execute("""
                        INSERT INTO image_metadata_new
                        SELECT image_id, model_name, date_taken, latitude, longitude,
                               description, location_name, location_country
                        FROM image_metadata
                    """)
                    conn.execute("DROP TABLE image_metadata")
                    conn.execute(
                        "ALTER TABLE image_metadata_new RENAME TO image_metadata"
                    )

            conn.commit()

    @contextmanager
    def review_slot(
        self, image_id: str, model_name: str, model_version: str
    ) -> Iterator[None]:
        """Coordinate cold reviews between threads, CLI processes and the desktop."""
        # Never hold a transaction on the real cache during an inference request.
        # SQLite provides portable, crash-released locks on bounded, empty files.
        # Collisions can only cause a wait. The caller rechecks the full key.
        db = self.db_path.resolve()
        folder = db.with_name(f".{db.name}.locks")
        folder.mkdir(mode=0o700, exist_ok=True)
        key = json.dumps([image_id, model_name, model_version]).encode()
        slot = hashlib.sha256(key).digest()[0] % 64
        with closing(sqlite3.connect(folder / f"{slot}.lock", timeout=120)) as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                raise OSError("Review busy or unavailable. Please retry.") from exc
            yield

    def get_inference(
        self, image_id: str, model_name: str, model_version: str
    ) -> RawInferenceResult | None:
        """Retrieve cached inference result."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """
                SELECT * FROM inference_results
                WHERE image_id = ? AND model_name = ? AND model_version = ?
                """,
                (image_id, model_name, model_version),
            )
            row = cursor.fetchone()
            if row is None:
                return None

            return RawInferenceResult(
                image_id=row["image_id"],
                model_name=row["model_name"],
                model_version=row["model_version"],
                raw_response=json.loads(row["raw_response"]),
                created_at=datetime.fromisoformat(row["created_at"]),
            )

    def store_inference(
        self,
        image_id: str,
        model_name: str,
        model_version: str,
        raw_response: dict,
    ) -> None:
        """Store inference result in cache."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO inference_results
                (image_id, model_name, model_version, raw_response, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    image_id,
                    model_name,
                    model_version,
                    json.dumps(raw_response),
                    datetime.now().isoformat(),
                ),
            )
            conn.commit()

    def get_attributes(
        self,
        image_id: str,
        model_name: str | None = None,
        model_version: str | None = None,
    ) -> NormalizedAttributes | None:
        """Retrieve cached normalized attributes.

        Args:
            image_id: Image hash.
            model_name: If provided, filter to this model.
            model_version: If provided, filter to this version.

        When all three are provided, does exact PK lookup.
        When partial/none, returns most recent by scored_at.
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row

            if model_name is not None and model_version is not None:
                cursor = conn.execute(
                    "SELECT * FROM normalized_attributes WHERE image_id = ? AND model_name = ? AND model_version = ?",
                    (image_id, model_name, model_version),
                )
            elif model_name is not None:
                cursor = conn.execute(
                    "SELECT * FROM normalized_attributes WHERE image_id = ? AND model_name = ? ORDER BY scored_at DESC LIMIT 1",
                    (image_id, model_name),
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM normalized_attributes WHERE image_id = ? ORDER BY scored_at DESC LIMIT 1",
                    (image_id,),
                )

            row = cursor.fetchone()
            if row is None:
                return None

            try:
                return NormalizedAttributes.model_validate(dict(row))
            except ValueError:
                # Omit an incomplete local model from comparisons. A normal
                # offline scoring run can then repair just this photo. Never
                # turn corrupt paid data into a new billable request.
                if row["model_name"].startswith("local/"):
                    return None
                raise

    def store_attributes(self, attributes: NormalizedAttributes) -> None:
        """Store normalized attributes in cache.

        Uses INSERT ... ON CONFLICT on composite PK (image_id, model_name, model_version)
        to preserve synced_at on updates.
        """
        scored_at_str = None
        if attributes.scored_at is not None:
            scored_at_str = attributes.scored_at.isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO normalized_attributes
                (image_id, composition, subject_strength, visual_appeal,
                 sharpness, exposure_balance, noise_level, model_name, model_version,
                 scored_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(image_id, model_name, model_version) DO UPDATE SET
                    composition = excluded.composition,
                    subject_strength = excluded.subject_strength,
                    visual_appeal = excluded.visual_appeal,
                    sharpness = excluded.sharpness,
                    exposure_balance = excluded.exposure_balance,
                    noise_level = excluded.noise_level,
                    scored_at = excluded.scored_at
                """,
                (
                    attributes.image_id,
                    attributes.composition,
                    attributes.subject_strength,
                    attributes.visual_appeal,
                    attributes.sharpness,
                    attributes.exposure_balance,
                    attributes.noise_level,
                    attributes.model_name,
                    attributes.model_version,
                    scored_at_str,
                ),
            )
            conn.commit()

    def mark_synced(self, rows: list[tuple[str, str, str]] | list[str]) -> None:
        """Mark attributes as synced by setting synced_at to now (UTC).

        Args:
            rows: List of (image_id, model_name, model_version) tuples,
                  or list of image_ids for backward compatibility.
        """
        if not rows:
            return
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.db_path) as conn:
            # Detect whether caller passed tuples or plain strings
            if isinstance(rows[0], str):
                # Backward compat: mark all rows for these image_ids
                placeholders = ",".join("?" for _ in rows)
                conn.execute(
                    f"UPDATE normalized_attributes SET synced_at = ? WHERE image_id IN ({placeholders})",
                    [now, *rows],
                )
            else:
                # New API: mark specific (image_id, model_name, model_version) rows
                for image_id, model_name, model_version in rows:
                    conn.execute(
                        "UPDATE normalized_attributes SET synced_at = ? WHERE image_id = ? AND model_name = ? AND model_version = ?",
                        (now, image_id, model_name, model_version),
                    )
            conn.commit()

    def list_unsynced_attributes(
        self,
        model_name: str | None = None,
        model_version: str | None = None,
    ) -> list[NormalizedAttributes]:
        """Return attributes that have never been synced or changed since last sync.

        Args:
            model_name: If provided, only return rows matching this model.
            model_version: If provided, also filter by version.
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row

            query = "SELECT * FROM normalized_attributes WHERE (synced_at IS NULL OR scored_at > synced_at)"
            params: list = []

            if model_name is not None:
                query += " AND model_name = ?"
                params.append(model_name)
            if model_version is not None:
                query += " AND model_version = ?"
                params.append(model_version)

            cursor = conn.execute(query, params)
            results = []
            for row in cursor.fetchall():
                scored_at = None
                if row["scored_at"]:
                    scored_at = datetime.fromisoformat(row["scored_at"])
                results.append(
                    NormalizedAttributes(
                        image_id=row["image_id"],
                        composition=row["composition"],
                        subject_strength=row["subject_strength"],
                        visual_appeal=row["visual_appeal"],
                        sharpness=row["sharpness"],
                        exposure_balance=row["exposure_balance"],
                        noise_level=row["noise_level"],
                        model_name=row["model_name"],
                        model_version=row["model_version"],
                        scored_at=scored_at,
                    )
                )
            return results

    def list_all_metadata_for(
        self,
        image_ids: list[str],
        model_name: str | None = None,
    ) -> dict[str, ImageMetadata]:
        """Batch lookup metadata by image_id list.

        Args:
            image_ids: List of image hashes to look up.
            model_name: If provided, return only metadata from this model.
                        If None, return one per image_id (latest by rowid).
        """
        if not image_ids:
            return {}
        result: dict[str, ImageMetadata] = {}
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            placeholders = ",".join("?" for _ in image_ids)

            if model_name is not None:
                cursor = conn.execute(
                    f"SELECT * FROM image_metadata WHERE image_id IN ({placeholders}) AND model_name = ?",
                    [*image_ids, model_name],
                )
            else:
                cursor = conn.execute(
                    f"SELECT * FROM image_metadata WHERE image_id IN ({placeholders})",
                    image_ids,
                )

            for row in cursor.fetchall():
                # When no model filter, last row wins (one per image_id)
                result[row["image_id"]] = _metadata_from_row(row)
        return result

    def has_attributes(
        self,
        image_id: str,
        model_name: str | None = None,
        model_version: str | None = None,
    ) -> bool:
        """Check if attributes exist for an image."""
        with sqlite3.connect(self.db_path) as conn:
            if model_name is not None and model_version is not None:
                cursor = conn.execute(
                    "SELECT 1 FROM normalized_attributes WHERE image_id = ? AND model_name = ? AND model_version = ?",
                    (image_id, model_name, model_version),
                )
            elif model_name is not None:
                cursor = conn.execute(
                    "SELECT 1 FROM normalized_attributes WHERE image_id = ? AND model_name = ?",
                    (image_id, model_name),
                )
            else:
                cursor = conn.execute(
                    "SELECT 1 FROM normalized_attributes WHERE image_id = ?",
                    (image_id,),
                )
            return cursor.fetchone() is not None

    def get_metadata(
        self,
        image_id: str,
        model_name: str | None = None,
    ) -> Optional[ImageMetadata]:
        """Retrieve cached image metadata.

        Args:
            image_id: Image hash.
            model_name: If provided, exact (image_id, model_name) lookup.
                        If None, returns latest by rowid (backward compat).
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row

            if model_name is not None:
                cursor = conn.execute(
                    "SELECT * FROM image_metadata WHERE image_id = ? AND model_name = ?",
                    (image_id, model_name),
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM image_metadata WHERE image_id = ? ORDER BY rowid DESC LIMIT 1",
                    (image_id,),
                )

            row = cursor.fetchone()
            return _metadata_from_row(row) if row is not None else None

    def store_metadata(
        self,
        image_id: str,
        metadata: ImageMetadata,
        model_name: str = "unknown",
    ) -> None:
        """Store image metadata in cache."""
        date_str = None
        if metadata.date_taken:
            date_str = metadata.date_taken.isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO image_metadata
                (image_id, model_name, date_taken, latitude, longitude, description, location_name, location_country)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    image_id,
                    model_name,
                    date_str,
                    metadata.latitude,
                    metadata.longitude,
                    metadata.description,
                    metadata.location_name,
                    metadata.location_country,
                ),
            )
            conn.commit()

    def has_metadata(
        self,
        image_id: str,
        model_name: str | None = None,
    ) -> bool:
        """Check if metadata exists for an image."""
        with sqlite3.connect(self.db_path) as conn:
            if model_name is not None:
                cursor = conn.execute(
                    "SELECT 1 FROM image_metadata WHERE image_id = ? AND model_name = ?",
                    (image_id, model_name),
                )
            else:
                cursor = conn.execute(
                    "SELECT 1 FROM image_metadata WHERE image_id = ?",
                    (image_id,),
                )
            return cursor.fetchone() is not None

    def get_critique(self, image_id: str) -> Optional[dict]:
        """Retrieve cached critique data."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM image_critique WHERE image_id = ?",
                (image_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return None

            improvements = []
            if row["improvements"]:
                improvements = json.loads(row["improvements"])

            return {
                "description": row["description"] or "",
                "explanation": row["explanation"] or "",
                "improvements": improvements,
            }

    def store_critique(
        self,
        image_id: str,
        description: str,
        explanation: str,
        improvements: list[str],
    ) -> None:
        """Store critique data in cache."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO image_critique
                (image_id, description, explanation, improvements, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    image_id,
                    description,
                    explanation,
                    json.dumps(improvements),
                    datetime.now().isoformat(),
                ),
            )
            conn.commit()

    def has_critique(self, image_id: str) -> bool:
        """Check if critique exists for an image."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT 1 FROM image_critique WHERE image_id = ?",
                (image_id,),
            )
            return cursor.fetchone() is not None
