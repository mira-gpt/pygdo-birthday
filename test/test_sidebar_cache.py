import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from redis.exceptions import ConnectionError

from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Events import Events
from gdo.base.Render import Mode
from gdo.birthday.method.refresh_counts import refresh_counts
from gdo.birthday.module_birthday import module_birthday
from gdo.date.Time import Time


class BirthdaySidebarCacheTest(unittest.TestCase):
    def setUp(self):
        self.module = module_birthday()
        self.now = datetime(2026, 12, 31, 23, tzinfo=timezone.utc)
        self.clock = self.enterContext(patch.object(Time, 'get_datetime', return_value=self.now))
        self.entries = {}
        self.redis = Mock()
        self.redis.get.side_effect = self.entries.get
        self.redis.set.side_effect = lambda key, value, *, ex: self.entries.__setitem__(key, value)
        self.enterContext(patch.object(Cache, 'RCACHE', self.redis))
        self.query = self.enterContext(patch.object(self.module, '_query_sidebar_birthday_counts',
                                                   return_value=(0, 0)))

    def test_sidebar_reuses_zero_counts_until_utc_day_rollover(self):
        self.assertEqual((0, 0), self.module.sidebar_birthday_counts())
        self.assertEqual((0, 0), self.module.sidebar_birthday_counts())
        self.query.assert_called_once_with(self.now.date())
        self.redis.set.assert_called_once_with('birthday:sidebar:counts:v1:2026-12-31', '[23, 0, 0]', ex=7200)
        self.clock.return_value += timedelta(hours=1)
        self.query.return_value = (1, 2)
        self.assertEqual((1, 2), self.module.sidebar_birthday_counts())
        self.query.assert_called_with(self.clock.return_value.date())

    def test_sql_fallback_on_redis_outage_or_malformed_entry(self):
        self.redis.get.side_effect = ConnectionError
        self.redis.set.side_effect = ConnectionError
        self.assertEqual((0, 0), self.module.sidebar_birthday_counts())
        self.redis.get.side_effect = None
        self.redis.get.return_value = b'{"bad": "value"}'
        self.assertEqual((0, 0), self.module.sidebar_birthday_counts())
        with patch.object(Cache, 'RCACHE', None):
            self.assertEqual((0, 0), self.module.sidebar_birthday_counts())
        self.assertEqual(3, self.query.call_count)

    def test_setting_events_refresh_after_commit_only(self):
        events = Events()
        with (patch.object(Application, 'EVENTS', events, create=True),
              patch.object(Application, 'transaction_depth', return_value=1),
              patch.object(Application, 'defer_after_commit') as defer):
            self.module.gdo_init()
            events.publish_sync('user_setting_birthday_changed', object(), '1980-12-31')
            events.publish_sync('user_setting_announce_my_birthday_changed', object(), '0')
            defer.assert_called_with(self.module.refresh_sidebar_birthday_counts)
            self.assertEqual(2, defer.call_count)
            self.query.assert_not_called()
            defer.call_args.args[0]()
        self.query.assert_called_once_with(self.now.date())

    def test_cron_skips_a_second_refresh_in_the_same_utc_hour(self):
        with patch.object(Application, 'get_mode', return_value=Mode.render_cli):
            method = refresh_counts()
        self.enterContext(patch.object(refresh_counts, 'gdo_module', return_value=self.module))
        self.assertEqual('0 * * * *', method.gdo_run_at())
        self.clock.return_value -= timedelta(hours=1)
        self.module.sidebar_birthday_counts()
        method.gdo_execute()
        self.query.assert_called_once()
        self.clock.return_value = self.now
        method.gdo_execute()
        self.assertEqual(2, self.query.call_count)
