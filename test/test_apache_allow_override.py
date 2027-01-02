import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader

from lampsible import cli
from lampsible.constants import PROJECT_DIR
from lampsible.lampsible import Lampsible


class TestApacheAllowOverride(unittest.TestCase):

    def run_lampsible(self, action='lamp-stack', **kwargs):
        with TemporaryDirectory() as tmp:
            lampsible = Lampsible(
                web_user='testuser',
                web_host='localhost',
                action=action,
                private_data_dir=str(Path(tmp) / 'runner'),
                ssl_certbot=False,
                **kwargs,
            )
            with patch.object(lampsible, '_install_galaxy_dependencies'), patch(
                'lampsible.lampsible.runner_interface.run'
            ) as runner, redirect_stdout(StringIO()):
                runner.return_value.rc = 0
                self.assertEqual(lampsible.run(), 0)
                return runner.call_args.kwargs['extravars']['apache_vhosts']

    def run_cli(self, action='lamp-stack', *args):
        with TemporaryDirectory() as tmp:
            argv = [
                'lampsible',
                'testuser@example.com',
                action,
                '--insecure-no-ssl',
                '--private-data-dir',
                str(Path(tmp) / 'runner'),
                *args,
            ]
            with patch.object(sys, 'argv', argv), patch(
                'lampsible.arg_validator.ArgValidator.get_pass_and_check',
                return_value='test-only-password',
            ), patch.object(Lampsible, '_install_galaxy_dependencies'), patch(
                'lampsible.lampsible.runner_interface.run'
            ) as runner, redirect_stdout(StringIO()):
                runner.return_value.rc = 0
                self.assertEqual(cli.main(), 0)
                return runner.call_args.kwargs['extravars']['apache_vhosts']

    def test_defaults_unchanged_without_flag(self):
        for action in ['lamp-stack', 'apache', 'joomla', 'typo3']:
            with self.subTest(action=action):
                vhosts = self.run_lampsible(action=action)
                self.assertFalse(vhosts[0]['allow_override'])

        for action in ['laravel', 'drupal', 'wordpress']:
            with self.subTest(action=action):
                vhosts = self.run_lampsible(action=action)
                self.assertTrue(vhosts[0]['allow_override'])

        self.assertFalse(
            self.run_lampsible(action='wordpress', wordpress_insecure_allow_xmlrpc=True)[0][
                'allow_override'
            ]
        )
        self.assertFalse(
            self.run_lampsible(action='suitecrm', suitecrm_version='7')[0]['allow_override']
        )
        self.assertTrue(
            self.run_lampsible(action='suitecrm', suitecrm_version='8')[0]['allow_override']
        )

    def test_library_flag_forces_allow_override(self):
        for action in ['lamp-stack', 'apache', 'joomla', 'typo3']:
            with self.subTest(action=action):
                vhosts = self.run_lampsible(action=action, apache_allow_override=True)
                self.assertTrue(vhosts[0]['allow_override'])

        self.assertTrue(
            self.run_lampsible(
                action='wordpress',
                wordpress_insecure_allow_xmlrpc=True,
                apache_allow_override=True,
            )[0]['allow_override']
        )
        self.assertTrue(
            self.run_lampsible(
                action='suitecrm',
                suitecrm_version='7',
                apache_allow_override=True,
            )[0]['allow_override']
        )

    def test_ssl_selfsigned_and_phpmyadmin_vhosts(self):
        vhosts = self.run_lampsible(
            action='lamp-stack',
            apache_allow_override=True,
            ssl_selfsigned=True,
            phpmyadmin=True,
        )
        by_name = {vhost['vhost_name']: vhost for vhost in vhosts}
        self.assertTrue(by_name['000-default']['allow_override'])
        self.assertTrue(by_name['000-default-ssl']['allow_override'])
        self.assertFalse(by_name['phpmyadmin']['allow_override'])

    def test_cli_flag_enabled_and_disabled(self):
        vhosts_default = self.run_cli('lamp-stack')
        self.assertFalse(vhosts_default[0]['allow_override'])

        vhosts_forced = self.run_cli('lamp-stack', '--apache-allow-override')
        self.assertTrue(vhosts_forced[0]['allow_override'])

        vhosts_apache = self.run_cli('apache', '--apache-allow-override')
        self.assertTrue(vhosts_apache[0]['allow_override'])

    def test_vhost_templates_render_allow_override_block(self):
        templates_dir = Path(PROJECT_DIR) / 'roles' / 'apache-vhosts' / 'templates'
        env = Environment(loader=FileSystemLoader(str(templates_dir)))

        vhosts_enabled = self.run_lampsible(
            action='lamp-stack',
            apache_allow_override=True,
            ssl_selfsigned=True,
        )
        vhosts_disabled = self.run_lampsible(
            action='lamp-stack',
            apache_allow_override=False,
            ssl_selfsigned=True,
        )

        for vhost in vhosts_enabled:
            rendered = env.get_template(f"{vhost['base_vhost_file']}.j2").render(item=vhost)
            with self.subTest(template=vhost['base_vhost_file'], allow_override=True):
                self.assertIn(f"<Directory {vhost['document_root']}>", rendered)
                self.assertIn('AllowOverride All', rendered)

        for vhost in vhosts_disabled:
            rendered = env.get_template(f"{vhost['base_vhost_file']}.j2").render(item=vhost)
            with self.subTest(template=vhost['base_vhost_file'], allow_override=False):
                self.assertNotIn('AllowOverride All', rendered)
