from gdo.base.GDT import GDT
from gdo.core.MethodCronjob import MethodCronjob


class refresh_counts(MethodCronjob):
    def gdo_run_at(self) -> str:
        return '0 * * * *'

    def gdo_execute(self) -> GDT:
        self.gdo_module().refresh_sidebar_birthday_counts_hourly()
        return self.empty()
