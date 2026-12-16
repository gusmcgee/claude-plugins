from tests.support.harness import GWTestCase


class RefsTest(GWTestCase):
    def test_every_reference_prints_without_a_profile(self) -> None:
        for name in ("pipeline", "humanize", "verify", "setup", "learn", "rules"):
            with self.subTest(name=name):
                result = self.state("refs", "print", name)
                self.assertEqual(result.code, 0)
                self.assertTrue(result.stdout.startswith("# "))
                self.assertNotIn("${", result.stdout)
