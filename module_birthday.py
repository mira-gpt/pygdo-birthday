from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from redis.exceptions import RedisError

from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.GDO_Module import GDO_Module
from gdo.base.GDO import GDO
from gdo.base.GDT import GDT
from gdo.base.Query import Query
from gdo.core.GDO_User import GDO_User
from gdo.core.GDT_Bool import GDT_Bool
from gdo.date.GDT_Date import GDT_Date
from gdo.date.Time import Time
from gdo.ui.GDT_Link import GDT_Link
from gdo.ui.GDT_PageLocation import GDT_PageLocation

if TYPE_CHECKING:
    from gdo.ui.GDT_Page import GDT_Page


class module_birthday(GDO_Module):
    COUNT_CACHE_PREFIX = 'birthday:sidebar:counts:v1'
    COUNT_CACHE_TTL = 2 * Time.ONE_HOUR

    def gdo_dependencies(self) -> list:
        return ['date', 'mail', 'table', 'ui', 'user']

    def gdo_classes(self) -> list[type[GDO]]:
        return []

    async def gdo_install(self):
        pass

    def gdo_module_config(self) -> list[GDT]:
        return [
            GDT_PageLocation('birthday_position').not_null().initial('_left_bar'),
        ]

    def gdo_user_config(self) -> list[GDT]:
        return []

    def gdo_user_settings(self) -> list[GDT]:
        return [
            GDT_Date('birthday'),
            GDT_Bool('email_me_birthdays').not_null().initial('0'),
            GDT_Bool('announce_my_birthday').not_null().initial('0'),
            GDT_Bool('birthday_reveal_age').not_null().initial('0'),
        ]

    def birthday_query(self) -> Query:
        query = GDO_User.table().select().only_select('gdo_user.*')
        GDO_User.join_setting(query, 'birthday')
        GDO_User.join_setting(query, 'announce_my_birthday')
        query.where("setting_birthday.uset_val IS NOT NULL")
        query.where("setting_announce_my_birthday.uset_val='1'")
        return query

    def upcoming_birthdays(self, days: int = 7) -> list[GDO_User]:
        today = Time.get_datetime().date()
        dates = {(today + timedelta(days=day)).strftime('%m-%d') for day in range(days)}
        return [
            user for user in self.birthday_query().exec()
            if (birthday := user.gdo_val('birthday')) and birthday[5:] in dates
        ]

    def upcoming_birthday_count(self, days: int = 7) -> int:
        return len(self.upcoming_birthdays(days))

    def _query_sidebar_birthday_counts(self, today: date) -> tuple[int, int]:
        dates = [GDO_User.quote((today + timedelta(days=day)).strftime('%m-%d')) for day in range(8)]
        month_day = "DATE_FORMAT(setting_birthday.uset_val, '%m-%d')"
        query = self.birthday_query().only_select(
            f'COALESCE(SUM({month_day}={dates[0]}), 0), COUNT(*)'
        ).where(f'{month_day} IN ({", ".join(dates)})')
        result = query.exec(False)
        try:
            today_count, total = map(int, result.fetch_row())
        finally:
            result.close()
        return today_count, total - today_count

    def _count_cache_key(self, today: date) -> str:
        return f'{self.COUNT_CACHE_PREFIX}:{today.isoformat()}'

    def _cached_sidebar_birthday_counts(self, today: date) -> list[int] | None:
        if (redis := Cache.RCACHE) is not None:
            try:
                cached = redis.get(self._count_cache_key(today))
                if cached is not None:
                    counts = json.loads(cached)
                    if (isinstance(counts, list) and len(counts) == 3
                            and all(type(count) is int and count >= 0 for count in counts)
                            and counts[0] < 24):
                        return counts
            except (RedisError, ValueError):
                pass
        return None

    def sidebar_birthday_counts(self) -> tuple[int, int]:
        now = Time.get_datetime()
        if (cached := self._cached_sidebar_birthday_counts(now.date())) is not None:
            return cached[1], cached[2]
        return self.refresh_sidebar_birthday_counts(now)

    def refresh_sidebar_birthday_counts(self, now: datetime | None = None) -> tuple[int, int]:
        now = now or Time.get_datetime()
        today = now.date()
        counts = self._query_sidebar_birthday_counts(today)
        if (redis := Cache.RCACHE) is not None:
            try:
                redis.set(self._count_cache_key(today), json.dumps((now.hour, *counts)), ex=self.COUNT_CACHE_TTL)
            except RedisError:
                pass
        return counts

    def refresh_sidebar_birthday_counts_hourly(self):
        if Cache.RCACHE is not None:
            now = Time.get_datetime()
            cached = self._cached_sidebar_birthday_counts(now.date())
            # The web runner can force a cronjob outside its nominal schedule.
            if cached is None or cached[0] != now.hour:
                self.refresh_sidebar_birthday_counts(now)

    def schedule_sidebar_birthday_refresh(self, *_):
        if Cache.RCACHE is None:
            return
        if Application.transaction_depth():
            Application.defer_after_commit(self.refresh_sidebar_birthday_counts)
        else:
            self.refresh_sidebar_birthday_counts()

    def gdo_init(self):
        self.subscribe('user_setting_birthday_changed', self.schedule_sidebar_birthday_refresh)
        self.subscribe('user_setting_announce_my_birthday_changed', self.schedule_sidebar_birthday_refresh)

    def gdo_load_scripts(self, page: 'GDT_Page'):
        self.add_js('js/pygdo-birthday.js')
        self.add_css('css/pygdo-birthday.css')

    def gdo_init_sidebar(self, page: 'GDT_Page'):
        if page_bar := self.get_config_value('birthday_position'):
            page_bar.add_field(
                GDT_Link().href(self.href('overview')).text('birthday_count', self.sidebar_birthday_counts()).icon('cake')
            )
