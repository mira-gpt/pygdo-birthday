from gdo.base.GDO import GDO
from gdo.base.Query import Query
from gdo.base.Render import Mode
from gdo.base.Trans import t
from gdo.base.Util import html
from gdo.core.GDO_User import GDO_User
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UserName import GDT_UserName
from gdo.date.GDT_Date import GDT_Date
from gdo.date.Time import Time
from gdo.table.MethodQueryTable import MethodQueryTable


class overview(MethodQueryTable):

    def gdo_method_hidden(self) -> bool:
        return True

    def gdo_table(self) -> GDO:
        return GDO_User.table()

    def gdo_table_headers(self) -> list:
        return [
            GDT_UserName('user_name').label('username'),
            GDT_Date('birthday'),
            GDT_String('birthday_year'),
        ]

    def gdo_table_query(self) -> Query:
        query = self.gdo_module().birthday_query()
        GDO_User.join_setting(query, 'birthday_reveal_age')
        return query.only_select(
            "gdo_user.*, DATE_FORMAT(setting_birthday.uset_val, '%m-%d') AS birthday, "
            "CASE WHEN setting_birthday_reveal_age.uset_val='1' "
            "THEN YEAR(setting_birthday.uset_val) END AS birthday_year, "
            "CASE WHEN setting_birthday_reveal_age.uset_val='1' "
            "THEN GREATEST(0, TIMESTAMPDIFF(YEAR, setting_birthday.uset_val, UTC_DATE())) END AS birthday_age"
        ).order(self.gdo_order_default()).nocache()

    def gdo_ordered(self) -> bool:
        return False

    def gdo_filtered(self) -> bool:
        # The date column is a month/day projection, not a full-date filter.
        return False

    @staticmethod
    def render_birthday_year(_field, user) -> str:
        year = user.gdo_val('birthday_year')
        age = user.gdo_val('birthday_age')
        if year is None or age is None:
            return ''
        values = (int(year), int(age))
        render = getattr(GDT_Date, 'render_birth_year', None)
        return render(*values) if render else t('birthday_year_and_age', values)

    @staticmethod
    def format_birthday(month_day: str | None) -> str:
        # The birthday module can update before the PyGDO Core date helpers.
        render = getattr(GDT_Date, 'render_birthday', None)
        return render(month_day) if render else (month_day or '---')

    def render_birthday(self, _field, user) -> str:
        value = html(self.format_birthday(user.gdo_val('birthday')))
        if user.gdo_val('birthday') == Time.get_datetime().strftime('%m-%d'):
            return f'<span class="birthday-today" title="{html(t("birthday_today"))}">🎂 {value}</span>'
        return value

    def render_gdo(self, user: GDO, mode: Mode):
        birthday = self.format_birthday(user.gdo_val('birthday'))
        year = self.render_birthday_year(None, user)
        if mode == Mode.render_json:
            return {'user_name': user.gdo_val('user_name'), 'birthday': birthday, 'birthday_year': year}
        mark = '🎂 ' if user.gdo_val('birthday') == Time.get_datetime().strftime('%m-%d') else ''
        text = f'{super().render_gdo(user, mode)} — {mark}{birthday}'
        return f'{text} — {year}' if year else text

    def gdo_order_default(self) -> str:
        return (
            "DATE_FORMAT(setting_birthday.uset_val, '%m-%d') < DATE_FORMAT(UTC_DATE(), '%m-%d') ASC, "
            "DATE_FORMAT(setting_birthday.uset_val, '%m-%d') ASC"
        )
