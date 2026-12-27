from graduates.obs import ObsAdapter, ObsUnavailable

from .models import TestPerson, TestSwitch


class TestObsAdapter(ObsAdapter):
    """Kurgusal OBS. Kesinti, test ekranından açılıp kapatılır."""

    __test__ = False

    def _source(self):
        if TestSwitch.load().obs_down:
            raise ObsUnavailable
        return TestPerson.objects.order_by("id")

    def find_by_national_id(self, national_id):
        return [p.payload for p in self._source().filter(national_id=national_id)[:2]]

    def find_by_person_id(self, person_id):
        return [p.payload for p in self._source().filter(payload__person_id=person_id)[:2]]

    def find_candidates(self, national_id, birth_date, graduation_year):
        people = self._source().filter(national_id=national_id, birth_date=birth_date)
        year = str(graduation_year)
        return [p.payload for p in people if any(d["graduation_date"][:4] == year for d in p.payload["degrees"])]

    def all_records(self):
        for person in self._source():
            yield person.payload
