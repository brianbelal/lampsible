import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lampsible import cli
from lampsible.lampsible import Lampsible


class TestPhpMyAdminExtensions(unittest.TestCase):

    def run_lampsible(self, action='lamp-stack', **kwargs):
        with TemporaryDirectory() as tmp:
            lampsible = Lampsible(
                web_user='testuser', web_host='localhost', action=action,
                private_data_dir=str(Path(tmp) / 'runner'),
                ssl_certbot=False, php_extensions=[], **kwargs
            )
            with patch.object(lampsible, '_install_galaxy_dependencies'), patch(
                'lampsible.lampsible.runner_interface.run'
            ) as runner, redirect_stdout(StringIO()):
                runner.return_value.rc = 0
                self.assertEqual(lampsible.run(), 0)
                return runner.call_args.kwargs['extravars']['php_packages_extra']

    def run_cli(self, *args):
        with TemporaryDirectory() as tmp:
            argv = [
                'lampsible', 'testuser@example.com', 'lamp-stack',
                '--database-username', 'testuser', '--database-name', 'testdb',
                '--insecure-no-ssl', '--private-data-dir', str(Path(tmp) / 'runner'),
                *args,
            ]
            with patch.object(sys, 'argv', argv), patch(
                'lampsible.arg_validator.ArgValidator.get_pass_and_check',
                return_value='test-only-password'
            ), patch.object(Lampsible, '_install_galaxy_dependencies'), patch(
                'lampsible.lampsible.runner_interface.run'
            ) as runner, redirect_stdout(StringIO()):
                runner.return_value.rc = 0
                self.assertEqual(cli.main(), 0)
                self.assertEqual(runner.call_args.kwargs['playbook'], 'lamp-stack.yml')
                return runner.call_args.kwargs['extravars']['php_packages_extra']

    def assert_required_packages(self, packages, prefix='php'):
        for extension in ['mysql', 'json', 'mbstring', 'zip', 'gd', 'xml']:
            with self.subTest(extension=extension):
                self.assertEqual(packages.count(f'{prefix}-{extension}'), 1)

    def test_library_with_phpmyadmin(self):
        self.assert_required_packages(self.run_lampsible(phpmyadmin=True))

    def test_library_without_phpmyadmin(self):
        self.assertEqual(
            self.run_lampsible(phpmyadmin=False),
            ['php', 'libapache2-mod-php', 'php-mysql']
        )

    def test_library_wordpress_with_phpmyadmin(self):
        packages = self.run_lampsible(action='wordpress', phpmyadmin=True)
        self.assert_required_packages(packages)
        # WordPress action extensions are still present (deduped).
        self.assertEqual(packages.count('php-mysql'), 1)
        self.assertEqual(packages.count('php-gd'), 1)

    def test_cli_with_phpmyadmin(self):
        self.assert_required_packages(self.run_cli('--phpmyadmin'))

    def test_cli_keeps_custom_extensions(self):
        packages = self.run_cli('--phpmyadmin', '--php-extensions', 'gd,curl,mysql')
        self.assert_required_packages(packages)
        self.assertIn('php-curl', packages)

    def test_cli_without_phpmyadmin(self):
        self.assertEqual(
            self.run_cli('--php-extensions', 'curl'),
            ['php', 'libapache2-mod-php', 'php-curl', 'php-mysql']
        )

    def test_cli_with_php_version(self):
        self.assert_required_packages(
            self.run_cli('--phpmyadmin', '--php-version', '8.3'), prefix='php8.3'
        )
