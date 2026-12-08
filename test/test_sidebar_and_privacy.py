from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock, patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.birthday.method.overview import overview
from gdo.birthday.module_birthday import module_birthday


class BirthdayDisplayTest(TestCase):
    def setUp(self):
        Application.mode(Mode.render_html)

    def test_sidebar_counts_today_separately_from_full_next_seven_days(self):
        module = module_birthday()
        query = Mock()
        query.only_select.return_value = query
        query.where.return_value = query
        query.exec.return_value.fetch_row.return_value = ['2', '5']
        now = datetime(2026, 12, 28, tzinfo=timezone.utc)
        with (patch.object(module, 'birthday_query', return_value=query),
              patch('gdo.birthday.module_birthday.GDO_User.quote', side_effect=lambda value: f"'{value}'"),
              patch('gdo.birthday.module_birthday.Time.get_datetime', return_value=now)):
            self.assertEqual((2, 3), module.sidebar_birthday_counts())
        condition = query.where.call_args.args[0]
        self.assertIn("'12-28'", condition)
        self.assertIn("'01-04'", condition)
        self.assertNotIn("'01-05'", condition)

    def test_sidebar_reuses_the_overview_link(self):
        module = module_birthday()
        page = Mock()
        with (patch.object(module, 'get_config_value', return_value=page._left_bar),
              patch.object(module, 'sidebar_birthday_counts', return_value=(2, 3))):
            module.gdo_init_sidebar(page)
        link = page._left_bar.add_field.call_args.args[0]
        self.assertIn('/birthday.overview.html', link._href)
        self.assertEqual((2, 3), link._text_args)

    def test_today_has_a_cake_and_hidden_year_stays_blank_in_json(self):
        row = Mock()
        values = {'user_name': 'User', 'birthday': '12-28', 'birthday_year': None, 'birthday_age': None}
        row.gdo_val.side_effect = values.get
        method = overview()
        with patch('gdo.birthday.method.overview.Time.get_datetime', return_value=datetime(2026, 12, 28)):
            self.assertIn('🎂', method.render_birthday(None, row))
            values['birthday'] = '12-29'
            self.assertNotIn('🎂', method.render_birthday(None, row))
        self.assertEqual('', method.render_birthday_year(None, row))
        self.assertEqual('', method.render_gdo(row, Mode.render_json)['birthday_year'])
        values.update(birthday_year=1980, birthday_age=46)
        with (patch('gdo.date.GDT_Date.t', side_effect=lambda _key, args: '%d, %dy' % args, create=True),
              patch('gdo.birthday.method.overview.t', side_effect=lambda _key, args: '%d, %dy' % args)):
            self.assertEqual('1980, 46y', method.render_birthday_year(None, row))

    def test_overview_also_renders_on_core_without_date_helpers(self):
        row = Mock()
        row.gdo_val.side_effect = {'birthday': '12-28', 'birthday_year': 1980, 'birthday_age': 46}.get
        with (patch('gdo.birthday.method.overview.GDT_Date', object),
              patch('gdo.birthday.method.overview.t', side_effect=lambda _key, args: '%d, %dy' % args)):
            self.assertEqual('12-28', overview.format_birthday(row.gdo_val('birthday')))
            self.assertEqual('1980, 46y', overview.render_birthday_year(None, row))

    def test_birthday_column_appends_eta_to_the_next_utc_occurrence(self):
        row = Mock()
        row.gdo_val.return_value = '01-01'
        now = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
        with (patch('gdo.birthday.method.overview.Time.get_datetime', return_value=now),
              patch('gdo.birthday.method.overview.Time.human_duration', return_value='12h') as duration,
              patch('gdo.birthday.method.overview.t', side_effect=lambda key, args: '(ETA: %s)' % args)):
            self.assertTrue(overview().render_birthday(None, row).endswith(' (ETA: 12h)'))
        duration.assert_called_once_with(12 * 3600, with_millis=False)

    def test_eta_handles_today_and_leap_day_without_needing_birth_year(self):
        now = datetime(2026, 2, 28, 12, tzinfo=timezone.utc)
        self.assertEqual(0, overview.birthday_eta('02-28', now))
        target = datetime(2028, 2, 29, tzinfo=timezone.utc)
        self.assertEqual((target - now).total_seconds(), overview.birthday_eta('02-29', now))
        self.assertIsNone(overview.birthday_eta('02-30', now))
