import unittest


class CreateAppTests(unittest.TestCase):
    def test_registers_application_routes_and_human_filter(self):
        from app import create_app

        app = create_app()
        rules = {(rule.rule, tuple(sorted(rule.methods - {"HEAD", "OPTIONS"}))) for rule in app.url_map.iter_rules()}

        self.assertIn(("/", ("GET",)), rules)
        self.assertIn(("/login", ("POST",)), rules)
        self.assertIn(("/lib", ("GET",)), rules)
        self.assertIn(("/stream/<int:mid>/<path:fname>", ("GET",)), rules)
        self.assertEqual(app.jinja_env.filters["human"](1536), "2 KB")

    def test_package_import_does_not_import_startup_module(self):
        import subprocess
        import sys

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys, app; assert 'app.app' not in sys.modules; assert 'app.config' not in sys.modules",
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
