import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from main import get_or_create_user, run_ingestion_with_retry
from src.core import db
from src.rendering import renderer
from src.tailoring.schemas import (
    ResumeEducation,
    ResumeHeader,
    ResumeProject,
    SkillGroup,
    TailoredResume,
)


def build_test_resume() -> TailoredResume:
    return TailoredResume(
        target_role="Software Engineer",
        header=ResumeHeader(full_name="Test User"),
        summary="Test software engineering profile.",
        education=ResumeEducation(
            institution="Test University",
            degree="B.S. Computer Science",
            graduation_date="2027",
        ),
        skills=[SkillGroup(category="Languages", items=["Python"])],
        projects=[
            ResumeProject(
                name="Test Project",
                tech_stack=["Python"],
                bullets=["Built a tested Python application."],
            )
        ],
        achievements_and_cp=["Solved 100 algorithm problems."],
    )


class DatabasePipelineTests(unittest.TestCase):
    def test_ingestion_retries_after_transient_error(self) -> None:
        operation = Mock(
            side_effect=[OSError("temporary file lock"), {"char_count": 120}]
        )
        update_input = Mock()
        with patch("builtins.input", return_value="y"):
            result = run_ingestion_with_retry(
                operation,
                label="test resume",
                max_attempts=2,
                interactive=True,
                update_input=update_input,
            )
        self.assertEqual(result, {"char_count": 120})
        self.assertEqual(operation.call_count, 2)
        update_input.assert_called_once_with()

    def test_init_upsert_dirty_flag_and_master_dossier(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            connections = []
            original_get_connection = db.get_connection

            def tracked_get_connection():
                connection = original_get_connection()
                connections.append(connection)
                return connection

            try:
                with (
                    patch.object(db, "DB_PATH", Path(temp_dir) / "test.db"),
                    patch.object(db, "get_connection", side_effect=tracked_get_connection),
                ):
                    db.init_db()
                    alice_id = db.create_or_get_user("alice", "Alice")
                    bob_id = db.create_or_get_user("bob", "Bob")
                    db.upsert_item(
                        alice_id,
                        source="github",
                        title="SignalBoard",
                        raw_content="Built a streaming telemetry dashboard.",
                        metadata={"language": "Python"},
                    )
                    dirty_items = db.get_dirty_items(alice_id)
                    self.assertEqual(len(dirty_items), 1)
                    self.assertEqual(dirty_items[0]["metadata"], {"language": "Python"})
                    item_id = dirty_items[0]["id"]
                    db.mark_item_synced(
                        alice_id,
                        item_id,
                        "Indexed backend project summary.",
                        False,
                    )
                    db.upsert_item(
                        bob_id,
                        source="github",
                        title="Bob Only",
                        raw_content="Bob Kotlin project.",
                        metadata={"language": "Kotlin"},
                    )
                    self.assertEqual(db.get_dirty_items(alice_id), [])
                    alice_dossier = db.build_master_dossier(alice_id)
                    self.assertIn("Indexed backend project summary.", alice_dossier)
                    self.assertNotIn("Bob Kotlin project.", alice_dossier)
                    db.upsert_item(
                        alice_id,
                        source="github",
                        title="SignalBoard",
                        raw_content="Updated streaming telemetry dashboard.",
                        metadata={"language": "Python", "tests": True},
                    )
                    self.assertEqual(len(db.get_dirty_items(alice_id)), 1)
            finally:
                for connection in connections:
                    connection.close()

    def test_interactive_user_intake_persists_contact_links(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            connections = []
            original_get_connection = db.get_connection

            def tracked_get_connection():
                connection = original_get_connection()
                connections.append(connection)
                return connection

            args = SimpleNamespace(
                username=None,
                full_name=None,
                email=None,
                phone=None,
                location=None,
                links=None,
                non_interactive=False,
                form_retries=3,
            )
            answers = [
                "candidate",
                "Casey Candidate",
                "casey@example.com",
                "+1 555 0100",
                "Toronto, ON",
                "github.com/casey, linkedin.com/in/casey",
            ]
            try:
                with (
                    patch.object(db, "DB_PATH", Path(temp_dir) / "test.db"),
                    patch.object(db, "get_connection", side_effect=tracked_get_connection),
                ):
                    db.init_db()
                    with patch("builtins.input", side_effect=answers):
                        user_id = get_or_create_user(args)
                    user = db.get_user(user_id)
                    self.assertEqual(user["full_name"], "Casey Candidate")
                    self.assertEqual(user["email"], "casey@example.com")
                    self.assertEqual(
                        user["links"],
                        ["github.com/casey", "linkedin.com/in/casey"],
                    )
            finally:
                for connection in connections:
                    connection.close()


class RendererPipelineTests(unittest.TestCase):
    def test_max_density_resume_renders_to_one_page(self) -> None:
        resume = build_test_resume()
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(renderer, "OUTPUT_DIR", Path(temp_dir)):
                result = renderer.render_one_page_resume(resume, output_filename="max_space_test.pdf")
            output_path = Path(result["output_path"])
            self.assertTrue(output_path.is_file())
            self.assertEqual(result["pages"], 1)


if __name__ == "__main__":
    unittest.main()
