import unittest

from AGI.services.note_service import AGINoteService


class NoteServiceTest(unittest.TestCase):
    def test_builds_note_record_with_title_and_content(self):
        service = AGINoteService()

        note = service.create_note(
            user_id="u1",
            title="Research Note",
            content="Skill traces improve reliability.",
            session_uuid="s1",
        )

        self.assertEqual(note["title"], "Research Note")
        self.assertEqual(note["content"], "Skill traces improve reliability.")
        self.assertEqual(note["session_uuid"], "s1")
        self.assertTrue(note["note_uuid"])


if __name__ == "__main__":
    unittest.main()
