"""End-to-end tests for upload and scoring flow.

These tests verify that the code matches the database schema,
catching issues like using non-existent columns.
"""

import ast
import re
from pathlib import Path


class TestSchemaCompatibility:
    """Tests to verify code matches database schema."""

    def get_migration_columns(self, table_name: str) -> set[str]:
        """Extract column names from migration files, including ALTER TABLE additions."""
        # Only the canonical migrations are applied by a clean Supabase install.
        root = Path(__file__).resolve().parents[3]
        migration_dir = root / "supabase" / "migrations"
        migration_sql = "\n".join(f.read_text() for f in sorted(migration_dir.glob("*.sql")))

        # Extract column definitions from CREATE TABLE
        columns = set()

        # Find CREATE TABLE block - handle IF NOT EXISTS
        create_match = re.search(
            rf"CREATE TABLE\s+(?:IF NOT EXISTS\s+)?(?:public\.)?{table_name}\s*\((.*?)\);",
            migration_sql,
            re.DOTALL | re.IGNORECASE,
        )

        if create_match:
            create_block = create_match.group(1)
            # Process line by line
            for line in create_block.split("\n"):
                line = line.strip()
                # Skip empty lines and comments
                if not line or line.startswith("--"):
                    continue
                # Skip constraints that aren't column definitions
                if line.upper().startswith(("UNIQUE(", "PRIMARY KEY(", "CONSTRAINT", "CHECK")):
                    continue
                # Extract column name (first word before space)
                # Column definitions look like: column_name TYPE ...
                match = re.match(
                    r"(\w+)\s+(?:UUID|TEXT|INTEGER|NUMERIC|JSONB|VARCHAR|TIMESTAMPTZ|BOOLEAN)",
                    line,
                    re.IGNORECASE,
                )
                if match:
                    columns.add(match.group(1).lower())

        for alter_match in re.finditer(
            rf"ALTER TABLE\s+(?:public\.)?{table_name}\s+ADD\s+COLUMN\s+(?:IF NOT EXISTS\s+)?(\w+)",
            migration_sql,
            re.IGNORECASE,
        ):
            columns.add(alter_match.group(1).lower())

        return columns

    def get_code_columns_for_update(self, router_path: Path, function_name: str) -> set[str]:
        """Extract top-level column names used in .update() calls within a function.

        Uses AST parsing to correctly handle nested dicts (e.g., model_scores: {...}).
        """
        source = router_path.read_text()
        columns = set()

        tree = ast.parse(source)

        for node in ast.walk(tree):
            # Find function definition
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == function_name
            ):
                # Walk inside the function
                for child in ast.walk(node):
                    # Look for method calls like .update({...})
                    if isinstance(child, ast.Call):
                        if (
                            isinstance(child.func, ast.Attribute)
                            and child.func.attr == "update"
                            and child.args
                            and isinstance(child.args[0], ast.Dict)
                        ):
                            # Extract only top-level keys from the dict
                            for key in child.args[0].keys:
                                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                                    columns.add(key.value.lower())
                break

        return columns

    def get_code_columns_for_insert(self, router_path: Path, table_name: str) -> set[str]:
        """Extract column names used in .insert() calls for a specific table."""
        source = router_path.read_text()
        columns = set()

        # Find insert dicts for the table
        # Pattern: .table("table_name").insert({...})
        insert_pattern = re.search(
            rf'\.table\("{table_name}"\)\.insert\(\s*\{{(.*?)\}}\s*\)',
            source,
            re.DOTALL,
        )

        if insert_pattern:
            insert_dict = insert_pattern.group(1)
            key_pattern = re.findall(r'"(\w+)"\s*:', insert_dict)
            columns.update(k.lower() for k in key_pattern)

        return columns

    def test_score_update_columns_exist_in_schema(self):
        """Verify all columns updated in score_library_photo exist in the migration."""
        migration_columns = self.get_migration_columns("scored_photos")

        router_path = Path(__file__).parent.parent / "api" / "services" / "library.py"
        code_columns = self.get_code_columns_for_update(router_path, "score_library_photo")

        assert code_columns, "No score update found by schema check"
        # Check that all code columns exist in migration
        missing_columns = code_columns - migration_columns
        assert not missing_columns, (
            f"Columns used in code but not in migration: {missing_columns}\n"
            f"Migration columns: {migration_columns}\n"
            f"Code columns: {code_columns}"
        )

    def test_upload_insert_columns_exist_in_schema(self):
        """Verify all columns inserted in save_library_photo exist in the migration."""
        migration_columns = self.get_migration_columns("scored_photos")

        router_path = Path(__file__).parent.parent / "api" / "services" / "library.py"
        code_columns = self.get_code_columns_for_insert(router_path, "scored_photos")

        assert code_columns, "No upload insert found by schema check"
        assert code_columns <= migration_columns

    def test_fresh_install_has_photo_pipeline_tables(self):
        for table in ["features_cache", "scoring_queue", "triage_jobs", "triage_photos"]:
            assert "id" in self.get_migration_columns(table)
        assert "image_hash" in self.get_migration_columns("scored_photos")
        assert "critique" in self.get_migration_columns("inference_cache")

    def test_credits_columns_exist_in_schema(self):
        """Verify credits table columns match schema."""
        migration_columns = self.get_migration_columns("credits")

        # Expected columns from the migration
        expected = {"user_id", "balance", "updated_at"}

        assert expected.issubset(migration_columns), (
            f"Expected columns {expected} not all in migration: {migration_columns}"
        )

    def test_no_scored_at_column_in_photo_library(self):
        api = Path(__file__).parent.parent / "api"
        for path in ["routers/photos.py", "services/library.py"]:
            assert "scored_at" not in (api / path).read_text(), f"Use updated_at in {path}"

    def test_inference_cache_columns_exist(self):
        """Verify inference_cache table columns match what code uses."""
        migration_columns = self.get_migration_columns("inference_cache")

        # Columns the code uses (including sync columns from migration)
        expected = {"user_id", "image_hash", "attributes", "updated_at", "scored_at"}

        assert expected.issubset(migration_columns), (
            f"Expected columns {expected} not all in migration: {migration_columns}"
        )


class TestMigrationSyntax:
    """Tests to verify migration files are valid."""

    def test_all_migrations_exist(self):
        """Verify all expected migration files exist."""
        migrations_dir = Path(__file__).parent.parent / "migrations"

        expected_migrations = [
            "001_credits.sql",
            "002_transactions.sql",
            "003_scored_photos.sql",
            "004_inference_cache.sql",
        ]

        for migration in expected_migrations:
            path = migrations_dir / migration
            assert path.exists(), f"Migration file not found: {migration}"

        # Also check supabase/migrations for canonical migration files
        repo_root = Path(__file__).parent.parent.parent.parent
        supabase_dir = repo_root / "supabase" / "migrations"
        expected_supabase = [
            "20250101000000_initial_schema.sql",
            "20260324000000_sync_columns.sql",
        ]
        for migration in expected_supabase:
            path = supabase_dir / migration
            assert path.exists(), f"Supabase migration file not found: {migration}"

    def test_migrations_have_valid_ddl(self):
        """Verify each migration contains valid DDL (CREATE TABLE or ALTER TABLE)."""
        migrations_dir = Path(__file__).parent.parent / "migrations"

        for migration_file in migrations_dir.glob("*.sql"):
            content = migration_file.read_text().upper()
            has_create = "CREATE TABLE" in content
            has_alter = "ALTER TABLE" in content
            has_create_function = "CREATE OR REPLACE FUNCTION" in content
            assert has_create or has_alter or has_create_function, (
                f"Migration {migration_file.name} doesn't contain "
                f"CREATE TABLE, ALTER TABLE, or CREATE FUNCTION"
            )

        # Also validate supabase/migrations
        repo_root = Path(__file__).parent.parent.parent.parent
        supabase_dir = repo_root / "supabase" / "migrations"
        for migration_file in supabase_dir.glob("*.sql"):
            content = migration_file.read_text().upper()
            has_create = "CREATE TABLE" in content
            has_alter = "ALTER TABLE" in content
            has_create_function = "CREATE OR REPLACE FUNCTION" in content
            has_create_policy = "CREATE POLICY" in content
            has_alter_function = "ALTER FUNCTION" in content
            assert any(
                [has_create, has_alter, has_create_function, has_create_policy, has_alter_function]
            ), f"Supabase migration {migration_file.name} does not contain DDL"
