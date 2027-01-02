"""Safe, mocked unit/config tests for Lampsible.

These tests do NOT run Ansible, do NOT connect to a remote host, and do NOT
change the local system. They mock Ansible Runner/Galaxy and assert the
configuration Lampsible would pass to Ansible (playbook, inventory, extravars).

How to add a new test (copy/paste):
    def test_my_action(self):
        r = self.run_lampsible(action='my-action', database_name='mydb')
        self.assertEqual(r.playbook, 'my-action.yml')
        self.assertEqual(r.extravars['database_name'], 'mydb')

For a case that needs object setup before run():
    def test_my_case(self):
        lampsible = self.make(action='mysql', database_name='mydb')
        lampsible.set_database_bind_address('0.0.0.0')
        r = self.run_lampsible_obj(lampsible)
        self.assertEqual(r.extravars['database_bind_address'], '0.0.0.0')

See also: test_cli_phpmyadmin_extensions() for the CLI wiring pattern, and
test/test_lampsible_integration.py for opt-in real-host smoke tests.
"""

import os
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader
from yaml import safe_load

from lampsible import __version__, cli
from lampsible.constants import *
from lampsible.lampsible import Lampsible


class TestLampsibleConfig(unittest.TestCase):

    def make(self, action='apache', web_user='testuser', web_host='example.com',
            **kwargs):
        """Build a Lampsible object with safe defaults (no run, no side effects)."""
        defaults = dict(
            web_user=web_user,
            web_host=web_host,
            action=action,
            ssl_certbot=False,
            ssl_test_cert=True,
            apache_server_admin='me@me.me',
            database_root_password='rootpassword',
            database_username=DEFAULT_DATABASE_USERNAME,
            database_password='password',
            database_host=DEFAULT_DATABASE_HOST,
        )
        defaults.update(kwargs)
        return Lampsible(**defaults)

    def run_lampsible_obj(self, lampsible):
        """Run a prepared Lampsible object with Ansible Runner/Galaxy mocked.

        Returns a SimpleNamespace with: rc, lampsible, playbook, inventory,
        extravars, runner.
        """
        with TemporaryDirectory() as tmp:
            lampsible.private_data_dir = str(Path(tmp) / 'runner')
            os.makedirs(lampsible.private_data_dir, exist_ok=True)
            with patch.object(lampsible, '_install_galaxy_dependencies'), patch(
                'lampsible.lampsible.runner_interface.run'
            ) as runner, redirect_stdout(StringIO()):
                runner.return_value.rc = 0
                runner.return_value.stats = {}
                rc = lampsible.run()
                return SimpleNamespace(
                    rc=rc,
                    lampsible=lampsible,
                    runner=runner,
                    called=runner.called,
                    playbook=runner.call_args.kwargs['playbook'] if runner.called else None,
                    inventory=runner.call_args.kwargs.get('inventory') if runner.called else None,
                    extravars=runner.call_args.kwargs.get('extravars') if runner.called else None,
                )

    def run_lampsible(self, *args, **kwargs):
        """Build and run with defaults; asserts rc==0 and runner was called."""
        r = self.run_lampsible_obj(self.make(*args, **kwargs))
        self.assertEqual(r.rc, 0)
        self.assertTrue(r.called)
        return r

    def assert_has_php_packages(self, extravars, extensions, prefix='php'):
        packages = extravars['php_packages_extra']
        for extension in extensions:
            with self.subTest(extension=extension):
                self.assertIn(f'{prefix}-{extension}', packages)

    def test_banner(self):
        lampsible = self.make(action='apache')
        self.assertIn(__version__, lampsible.banner)

    def test_dump_ansible_facts(self):
        # dump-ansible-facts uses ansible (run_command), not ansible-runner.
        lampsible = self.make(action='dump-ansible-facts')
        with TemporaryDirectory() as tmp:
            lampsible.private_data_dir = str(Path(tmp) / 'runner')
            os.makedirs(lampsible.private_data_dir, exist_ok=True)
            with patch.object(lampsible, '_install_galaxy_dependencies'), patch(
                'lampsible.lampsible.run_command'
            ) as run_command, redirect_stdout(StringIO()):
                rc = lampsible.run()
        self.assertEqual(rc, 0)
        self.assertEqual(run_command.call_args.kwargs['executable_cmd'], 'ansible')
        self.assertEqual(
            run_command.call_args.kwargs['cmdline_args'],
            ['-i', 'testuser@example.com,', 'ungrouped', '-m', 'setup']
        )

    def test_apache(self):
        r = self.run_lampsible(action='apache')
        self.assertEqual(r.playbook, 'apache.yml')
        self.assertFalse(r.extravars['ssl_selfsigned'])
        self.assertFalse(r.extravars['ssl_certbot'])
        vhost = r.extravars['apache_vhosts'][0]
        self.assertEqual(vhost['vhost_name'], DEFAULT_APACHE_VHOST_NAME)
        self.assertEqual(vhost['document_root'], DEFAULT_APACHE_DOCUMENT_ROOT)
        self.assertEqual(vhost['server_admin'], 'me@me.me')

    def test_ssl_selfsigned(self):
        r = self.run_lampsible(action='apache', ssl_selfsigned=True)
        self.assertTrue(r.extravars['ssl_selfsigned'])
        self.assertEqual(r.extravars['apache_custom_conf_name'], 'ssl-params')
        vhosts = r.extravars['apache_vhosts']
        self.assertEqual(len(vhosts), 2)
        self.assertEqual(vhosts[1]['base_vhost_file'], 'default-ssl.conf')
        self.assertEqual(vhosts[1]['vhost_name'], f'{DEFAULT_APACHE_VHOST_NAME}-ssl')

    def test_mysql(self):
        r = self.run_lampsible(action='mysql', database_name='test_database')
        self.assertEqual(r.playbook, 'mysql.yml')
        self.assertEqual(r.extravars['database_name'], 'test_database')
        self.assertEqual(r.extravars['database_host'], DEFAULT_DATABASE_HOST)

    def test_database_bind_address(self):
        r = self.run_lampsible(action='mysql', database_name='test_database')
        self.assertEqual(r.extravars['database_bind_address'], DEFAULT_DATABASE_BIND_ADDRESS)

        lampsible = self.make(action='mysql', database_name='test_database')
        lampsible.set_database_bind_address('0.0.0.0')
        self.assertEqual(lampsible.database_bind_address, '0.0.0.0')
        r = self.run_lampsible_obj(lampsible)
        self.assertEqual(r.rc, 0)
        self.assertEqual(r.extravars['database_bind_address'], '0.0.0.0')

    def test_database_user_full_privilege(self):
        lampsible = self.make(action='mysql', database_name='test_database')
        lampsible.set_database_user_full_privilege(True)
        self.assertTrue(lampsible.database_user_full_privilege)

    def test_simple_php(self):
        r = self.run_lampsible(action='php')
        self.assertEqual(r.playbook, 'php.yml')
        self.assertIn('php', r.extravars['php_packages_extra'])
        self.assertIn('libapache2-mod-php', r.extravars['php_packages_extra'])

    def test_full_php(self):
        r = self.run_lampsible(
            action='php',
            php_extensions=['php-mysql', 'php-xml', 'php-gd', 'php-curl', 'php-mbstring'],
            php_memory_limit='512M',
            php_upload_max_filesize='8M',
            php_post_max_size='8M',
            php_max_execution_time='66',
            php_max_input_time='66',
            php_max_file_uploads='21',
            php_allow_url_fopen=False,
            php_error_reporting='E_ALL',
            composer_packages=['drush/drush', 'guzzlehttp/guzzle'],
            composer_project='drupal/recommended-project',
            composer_working_directory='/var/www/html/test-app',
        )
        extravars = r.extravars
        for ext in ['php-mysql', 'php-xml', 'php-gd', 'php-curl', 'php-mbstring']:
            self.assertIn(ext, extravars['php_packages_extra'])
        self.assertEqual(extravars['php_memory_limit'], '512M')
        self.assertEqual(extravars['php_upload_max_filesize'], '8M')
        self.assertEqual(extravars['php_post_max_size'], '8M')
        self.assertEqual(extravars['php_max_execution_time'], '66')
        self.assertEqual(extravars['php_max_input_time'], '66')
        self.assertEqual(extravars['php_max_file_uploads'], '21')
        self.assertEqual(extravars['php_allow_url_fopen'], 'Off')
        self.assertEqual(extravars['php_error_reporting'], 'E_ALL')
        # Very important that this ends up 'Off' on server unless explicitly set.
        self.assertEqual(extravars['php_display_errors'], 'Off')
        self.assertEqual(extravars['composer_packages'], ['drush/drush', 'guzzlehttp/guzzle'])
        self.assertEqual(extravars['composer_project'], 'drupal/recommended-project')
        self.assertEqual(extravars['composer_working_directory'], '/var/www/html/test-app')

    def test_extra_apt_packages(self):
        r = self.run_lampsible(action='apache', extra_packages=['tmux', 'neofetch'])
        self.assertEqual(r.extravars['extra_packages'], ['tmux', 'neofetch'])

    def test_cli_phpmyadmin_extensions(self):
        # CLI-path coverage (arg parsing + validator + Lampsible wiring), mocked.
        with TemporaryDirectory() as tmp:
            argv = [
                'lampsible', 'testuser@example.com', 'lamp-stack',
                '--database-username', 'testuser', '--database-name', 'testdb',
                '--insecure-no-ssl', '--phpmyadmin',
                '--private-data-dir', str(Path(tmp) / 'runner'),
            ]
            with patch.object(sys, 'argv', argv), patch(
                'lampsible.arg_validator.ArgValidator.get_pass_and_check',
                return_value='test-only-password'
            ), patch.object(Lampsible, '_install_galaxy_dependencies'), patch(
                'lampsible.lampsible.runner_interface.run'
            ) as runner, redirect_stdout(StringIO()):
                runner.return_value.rc = 0
                runner.return_value.stats = {}
                self.assertEqual(cli.main(), 0)
                self.assertEqual(runner.call_args.kwargs['playbook'], 'lamp-stack.yml')
                packages = runner.call_args.kwargs['extravars']['php_packages_extra']
        for extension in REQUIRED_PHP_EXTENSIONS['phpmyadmin']:
            with self.subTest(extension=extension):
                self.assertEqual(packages.count(f'php-{extension}'), 1)

    def test_lamp_stack(self):
        r = self.run_lampsible(
            action='lamp-stack',
            database_name='test_database',
            php_extensions=['php-mysql', 'php-xml'],
        )
        self.assertEqual(r.playbook, 'lamp-stack.yml')
        self.assertEqual(r.extravars['database_name'], 'test_database')
        for ext in ['php-mysql', 'php-xml']:
            self.assertIn(ext, r.extravars['php_packages_extra'])

    def test_wordpress(self):
        r = self.run_lampsible(action='wordpress', database_name='wordpress', admin_password='password')
        extravars = r.extravars
        self.assertEqual(r.playbook, 'wordpress.yml')
        self.assertEqual(extravars['database_name'], 'wordpress')
        self.assertEqual(extravars['database_table_prefix'], 'wp_')
        self.assertEqual(extravars['wordpress_version'], DEFAULT_WORDPRESS_VERSION)
        self.assertEqual(extravars['wordpress_locale'], DEFAULT_WORDPRESS_LOCALE)
        for ext in ['php-mysql', 'php-gd']:
            self.assertIn(ext, extravars['php_packages_extra'])
        vhost = extravars['apache_vhosts'][0]
        self.assertEqual(vhost['vhost_name'], 'wordpress')
        self.assertEqual(vhost['document_root'], f'{DEFAULT_APACHE_DOCUMENT_ROOT}/wordpress')
        self.assertTrue(vhost['allow_override'])

    def test_wordpress_theme(self):
        r = self.run_lampsible(
            action='wordpress', database_name='wordpress',
            admin_password='password', wordpress_theme='frutiger-aero',
        )
        self.assertEqual(r.extravars['wordpress_theme'], 'frutiger-aero')

    def test_wordpress_plugins(self):
        plugins = ['akismet', 'bbpress', 'wordpress-seo', 'wordfence']
        r = self.run_lampsible(
            action='wordpress', database_name='wordpress',
            admin_password='password', wordpress_plugins=plugins,
        )
        self.assertEqual(r.extravars['wordpress_plugins'], plugins)

    def test_joomla(self):
        r = self.run_lampsible(action='joomla', database_name='joomla', admin_password='passwordpassword')
        extravars = r.extravars
        self.assertEqual(r.playbook, 'joomla.yml')
        self.assertEqual(extravars['database_name'], 'joomla')
        self.assertEqual(extravars['joomla_version'], DEFAULT_JOOMLA_VERSION)
        self.assertEqual(extravars['joomla_admin_full_name'], DEFAULT_JOOMLA_ADMIN_FULL_NAME)
        for ext in ['php-simplexml', 'php-dom', 'php-zip', 'php-gd', 'php-mysql']:
            self.assertIn(ext, extravars['php_packages_extra'])
        vhost = extravars['apache_vhosts'][0]
        self.assertEqual(vhost['vhost_name'], 'joomla')
        self.assertEqual(vhost['document_root'], f'{DEFAULT_APACHE_DOCUMENT_ROOT}/joomla')

    def test_drupal(self):
        r = self.run_lampsible(action='drupal', database_name='drupal', admin_password='password')
        extravars = r.extravars
        self.assertEqual(r.playbook, 'drupal.yml')
        self.assertEqual(extravars['database_name'], 'drupal')
        self.assertEqual(extravars['drupal_profile'], DEFAULT_DRUPAL_PROFILE)
        self.assertEqual(extravars['composer_project'], 'drupal/recommended-project')
        self.assertEqual(
            extravars['composer_working_directory'],
            f'{DEFAULT_APACHE_DOCUMENT_ROOT}/drupal'
        )
        self.assertIn('drush/drush', extravars['composer_packages'])
        for ext in ['php-mysql', 'php-xml', 'php-gd', 'php-curl', 'php-mbstring']:
            self.assertIn(ext, extravars['php_packages_extra'])
        vhost = extravars['apache_vhosts'][0]
        self.assertEqual(vhost['document_root'], f'{DEFAULT_APACHE_DOCUMENT_ROOT}/drupal/web')
        self.assertTrue(vhost['allow_override'])

    def test_typo3(self):
        r = self.run_lampsible(action='typo3', database_name='typo3', admin_password='P@ssword1')
        extravars = r.extravars
        self.assertEqual(r.playbook, 'typo3.yml')
        self.assertEqual(r.lampsible.typo3_version, DEFAULT_TYPO3_VERSION)
        self.assertEqual(
            extravars['composer_project'],
            f'typo3/cms-base-distribution:~{DEFAULT_TYPO3_VERSION}'
        )
        self.assertEqual(
            extravars['composer_working_directory'],
            f'{DEFAULT_APACHE_DOCUMENT_ROOT}/typo3'
        )
        for ext in ['php-mysql', 'php-pdo', 'php-xml', 'php-tokenizer', 'php-mbstring', 'php-intl']:
            self.assertIn(ext, extravars['php_packages_extra'])
        vhost = extravars['apache_vhosts'][0]
        self.assertEqual(vhost['document_root'], f'{DEFAULT_APACHE_DOCUMENT_ROOT}/typo3/public')

    def test_extra_env_vars(self):
        r = self.run_lampsible(action='apache', extra_env_vars={'HELLO': 'world', 'FOO': 'bar'})
        self.assertCountEqual(r.extravars['extra_env_vars'], ['HELLO=world', 'FOO=bar'])

    def test_laravel(self):
        r = self.run_lampsible(
            action='laravel',
            database_name='laravel',
            app_name='my-laravel-app',
            app_build_path='/path/to/my-laravel-app-2.0.tar.gz',
            extra_env_vars={'I_SHOULD_BE_IN': '.env-and-not-in-envvars'},
        )
        extravars = r.extravars
        self.assertEqual(r.playbook, 'laravel.yml')
        self.assertEqual(extravars['database_name'], 'laravel')
        self.assertEqual(extravars['app_name'], 'my-laravel-app')
        self.assertEqual(extravars['app_source_root'], f'{DEFAULT_APACHE_DOCUMENT_ROOT}/my-laravel-app')
        # Laravel env vars go to .env (laravel_extra_env_vars), not Apache envvars.
        self.assertEqual(extravars['laravel_extra_env_vars'], ['I_SHOULD_BE_IN=.env-and-not-in-envvars'])
        self.assertEqual(extravars['extra_env_vars'], [])
        for ext in ['php-mysql', 'php-xml', 'php-mbstring']:
            self.assertIn(ext, extravars['php_packages_extra'])
        vhost = extravars['apache_vhosts'][0]
        self.assertEqual(vhost['document_root'], f'{DEFAULT_APACHE_DOCUMENT_ROOT}/my-laravel-app/public')
        self.assertEqual(vhost['vhost_name'], 'my-laravel-app')
        self.assertTrue(vhost['allow_override'])

    def test_suitecrm(self):
        r = self.run_lampsible(
            action='suitecrm', database_name='suitecrm',
            admin_password='password', suitecrm_demo_data=True,
        )
        extravars = r.extravars
        self.assertEqual(r.playbook, 'suitecrm.yml')
        self.assertEqual(extravars['suitecrm_version'], DEFAULT_SUITECRM_VERSION)
        self.assertTrue(extravars['suitecrm_demo_data'])
        self.assertEqual(extravars['suitecrm_build_url'], SUITECRM_BUILD_URLS[DEFAULT_SUITECRM_VERSION])
        for ext in ['php-curl', 'php-intl', 'php-json', 'php-gd', 'php-mbstring',
                    'php-mysql', 'php-soap', 'php-xml', 'php-zip', 'php-ldap']:
            self.assertIn(ext, extravars['php_packages_extra'])
        vhost = extravars['apache_vhosts'][0]
        self.assertEqual(vhost['document_root'], f'{DEFAULT_APACHE_DOCUMENT_ROOT}/suitecrm/public')
        self.assertTrue(vhost['allow_override'])

    def test_phpmyadmin(self):
        r = self.run_lampsible(
            action='lamp-stack', database_name='test_database',
            phpmyadmin=True, php_extensions=['php-mysql'],
        )
        extravars = r.extravars
        self.assertTrue(extravars['phpmyadmin'])
        vhosts = extravars['apache_vhosts']
        self.assertEqual(len(vhosts), 2)
        self.assertEqual(vhosts[1]['document_root'], '/usr/share/phpmyadmin')
        self.assertEqual(vhosts[1]['vhost_name'], 'phpmyadmin')
        self.assertEqual(vhosts[1]['server_name'], 'phpmyadmin')
        self.assertFalse(vhosts[1]['allow_override'])
        for extension in REQUIRED_PHP_EXTENSIONS['phpmyadmin']:
            self.assertIn(f'php-{extension}', extravars['php_packages_extra'])

    def test_phpmyadmin_custom_database_port(self):
        r = self.run_lampsible(
            action='lamp-stack',
            database_name='test_database',
            database_port=3307,
            phpmyadmin=True,
        )
        self.assertTrue(r.extravars['phpmyadmin'])
        self.assertEqual(r.extravars['database_host'], DEFAULT_DATABASE_HOST)
        self.assertEqual(r.extravars['database_port'], 3307)

    def test_cli_phpmyadmin_custom_database_port(self):
        with TemporaryDirectory() as tmp:
            argv = [
                'lampsible', 'testuser@example.com', 'lamp-stack',
                '--database-port', '3307',
                '--phpmyadmin',
                '--ssl-test-cert',
                '--email-for-ssl', 'me@me.me',
                '--private-data-dir', str(Path(tmp) / 'runner'),
            ]
            with patch.object(sys, 'argv', argv), patch.object(
                Lampsible, '_install_galaxy_dependencies'
            ), patch(
                'lampsible.lampsible.runner_interface.run'
            ) as runner, redirect_stdout(StringIO()):
                runner.return_value.rc = 0
                runner.return_value.stats = {}
                self.assertEqual(cli.main(), 0)
                extravars = runner.call_args.kwargs['extravars']
        self.assertTrue(extravars['phpmyadmin'])
        self.assertEqual(extravars['database_host'], DEFAULT_DATABASE_HOST)
        self.assertEqual(extravars['database_port'], 3307)

    def test_phpmyadmin_role_configures_database_port(self):
        role_dir = Path(PROJECT_DIR) / 'roles' / 'phpmyadmin'
        with open(role_dir / 'tasks' / 'main.yml', 'r') as stream:
            tasks = safe_load(stream)

        template_tasks = [t for t in tasks if 'template' in t]
        self.assertEqual(len(template_tasks), 1)
        template_args = template_tasks[0]['template']
        self.assertEqual(template_args['src'], 'lampsible.php.j2')
        self.assertEqual(template_args['dest'], '/etc/phpmyadmin/conf.d/lampsible.php')

        # Ensure config snippet is written before Apache is reloaded.
        task_indices = {
            next(k for k in t if k != 'name'): idx
            for idx, t in enumerate(tasks)
        }
        self.assertLess(task_indices['apt'], task_indices['template'])
        self.assertLess(task_indices['template'], task_indices['service'])

        env = Environment(loader=FileSystemLoader(str(role_dir / 'templates')))
        tmpl = env.get_template('lampsible.php.j2')

        rendered_custom = tmpl.render(database_host='localhost', database_port=3307)
        self.assertIn("$cfg['Servers'][1]['host'] = 'localhost';", rendered_custom)
        self.assertIn("$cfg['Servers'][1]['port'] = '3307';", rendered_custom)

        rendered_remote = tmpl.render(database_host='10.0.1.2', database_port=6033)
        self.assertIn("$cfg['Servers'][1]['host'] = '10.0.1.2';", rendered_remote)
        self.assertIn("$cfg['Servers'][1]['port'] = '6033';", rendered_remote)

        rendered_defaults = tmpl.render(database_host=None, database_port=None)
        self.assertIn("$cfg['Servers'][1]['host'] = 'localhost';", rendered_defaults)
        self.assertIn("$cfg['Servers'][1]['port'] = '3306';", rendered_defaults)

    def test_galaxy_force_flags(self):
        # Galaxy install uses ansible-galaxy (run_command), not ansible-runner.
        lampsible = self.make(action='php', galaxy_force=True, galaxy_force_with_deps=True)
        with TemporaryDirectory() as tmp:
            lampsible.private_data_dir = str(Path(tmp) / 'runner')
            os.makedirs(lampsible.private_data_dir, exist_ok=True)
            with patch('lampsible.lampsible.run_command') as run_command, patch(
                'lampsible.lampsible.runner_interface.run'
            ) as runner, redirect_stdout(StringIO()):
                runner.return_value.rc = 0
                runner.return_value.stats = {}
                rc = lampsible.run()
        self.assertEqual(rc, 0)
        galaxy_calls = run_command.call_args_list
        self.assertEqual(galaxy_calls[0].kwargs['executable_cmd'], 'ansible-galaxy')
        self.assertIn('--force', galaxy_calls[0].kwargs['cmdline_args'])
        self.assertIn('--force-with-deps', galaxy_calls[0].kwargs['cmdline_args'])
        self.assertIn('collection', galaxy_calls[0].kwargs['cmdline_args'])
        self.assertEqual(galaxy_calls[1].kwargs['executable_cmd'], 'ansible-galaxy')
        self.assertIn('role', galaxy_calls[1].kwargs['cmdline_args'])

    def test_www_subdomain(self):
        lampsible = self.make(action='apache', www_subdomain=True)
        self.assertCountEqual(
            [lampsible.web_host, f'www.{lampsible.web_host}'],
            lampsible.web_domains
        )
        r = self.run_lampsible_obj(lampsible)
        self.assertEqual(r.rc, 0)
        self.assertEqual(
            r.extravars['certbot_domains_string'],
            '-d example.com -d www.example.com'
        )
