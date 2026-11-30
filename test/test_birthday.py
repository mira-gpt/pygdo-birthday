import os
import unittest

from gdo.base.Application import Application
from gdo.base.ModuleLoader import ModuleLoader
from gdo.birthday.method.overview import overview
from gdo.birthday.module_birthday import module_birthday
from gdo.birthday.method.weekly_birthdays import weekly_birthdays
from gdo.date.Time import Time
from gdotest.TestUtil import cli_plug, reinstall_module, cli_gizmore, GDOTestCase, WebPlug, install_module, web_plug


class module_birthday_Test(GDOTestCase):

    async def asyncSetUp(self):
        await super().asyncSetUp()
        Application.init(os.path.dirname(__file__ + "/../../../../"))
        loader = ModuleLoader.instance()
        install_module('birthday')
        loader.load_modules_db(True)
        WebPlug.COOKIES = {}
        Application.init_cli()
        loader.init_modules(True, True)
        loader.init_cli()

    def test_00_reinstall(self):
        reinstall_module('birthday')
        self.assertIs(type(module_birthday.instance()), module_birthday, "Cannot re-install module birthday.")

    def test_03_overview_cli(self):
        giz =  cli_gizmore()
        out = cli_plug(giz, "$birthday.overview")
        self.assertIsNotNone(out, '$birthday.overview does not work.')

    def test_04_weekly_cron_and_settings(self):
        module = module_birthday.instance()
        self.assertEqual('0 8 * * MON', weekly_birthdays().gdo_run_at())
        self.assertEqual('_left_bar', module.gdo_module_config()[0].get_initial())
        self.assertEqual(
            ['birthday', 'email_me_birthdays', 'announce_my_birthday', 'birthday_reveal_age'],
            [gdt.get_name() for gdt in module.gdo_user_settings()],
        )

    def test_02_overview_web(self):
        giz =  cli_gizmore()
        out = web_plug("birthday.overview.html")
        self.assertIsNotNone(out, 'birthday.overview.html does not work.')

    def test_05_overview_projects_age_only_while_opted_in(self):
        user = cli_gizmore()
        settings = ('birthday', 'announce_my_birthday', 'birthday_reveal_age')
        previous = [user.get_setting_val(key) for key in settings]
        method = overview().module(module_birthday.instance())

        def birthday_row():
            return method.gdo_table_query().where(f'user_id={user.get_id()}').first().exec().fetch_object()

        try:
            user.save_setting('birthday', '1980-01-01')
            user.save_setting('announce_my_birthday', '1')
            for reveal in ('0', '1', '0'):
                user.save_setting('birthday_reveal_age', reveal)
                row = birthday_row()
                self.assertEqual('01-01', row.gdo_val('birthday'))
                if reveal == '1':
                    self.assertEqual(1980, int(row.gdo_val('birthday_year')))
                    self.assertEqual(Time.get_datetime().year - 1980, int(row.gdo_val('birthday_age')))
                else:
                    self.assertIsNone(row.gdo_val('birthday_year'))
                    self.assertIsNone(row.gdo_val('birthday_age'))
        finally:
            for key, value in zip(settings, previous):
                user.reset_setting(key)
                if value:
                    user.save_setting(key, value)


if __name__ == '__main__':
    unittest.main()
