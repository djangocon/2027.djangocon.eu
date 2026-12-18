"""The facts about this edition, read from ``content/event.json``.

Name, address, dates, venue and tickets used to be written out wherever they
were needed: the schema.org markup, the calendar feed, the share tags, the
ticket cards, the countdown. They are read from one file now, so the next
edition changes them in one place and nothing is left saying last year's
venue. Like the other content files it is re-read when it changes.
"""

import datetime as dt
from dataclasses import dataclass
from urllib.parse import urlsplit

from django.utils import timezone

from djangocon.site.utils.content import load_json

EVENT_FILE = "event.json"


@dataclass(frozen=True)
class Venue:
    name: str
    street: str
    postal_code: str
    city: str
    region: str
    country: str
    country_code: str
    latitude: float
    longitude: float

    @property
    def address(self) -> str:
        """ "SoWi University Innsbruck, Universitätsstrasse 15, 6020 Innsbruck, Austria" """
        return f"{self.name}, {self.street}, {self.postal_code} {self.city}, {self.country}"


@dataclass(frozen=True)
class Ticket:
    name: str
    price: int
    description: str


@dataclass(frozen=True)
class Event:
    name: str
    site: str
    start: dt.date
    end: dt.date
    sprints_start: dt.date
    doors_open: dt.time
    venue: Venue
    tickets_url: str
    tickets: tuple[Ticket, ...]

    @property
    def domain(self) -> str:
        """ "2027.djangocon.eu" """
        return urlsplit(self.site).netloc

    @property
    def year(self) -> int:
        return self.start.year

    def date_range(self, dash: str, *, year: bool) -> str:
        """ "17-21 February 2027", or "27 February - 3 March 2027" across two months."""
        end = f"{self.end.day} {self.end:%B %Y}" if year else f"{self.end.day} {self.end:%B}"
        if self.start.month == self.end.month:
            return f"{self.start.day}{dash}{end}"
        return f"{self.start.day} {self.start:%B} {dash} {end}"

    @property
    def dates(self) -> str:
        """The dates with an en dash and the year, for text a visitor reads."""
        return self.date_range(chr(0x2013), year=True)

    @property
    def dates_ascii(self) -> str:
        """ "17-21 February 2027", for meta descriptions."""
        return self.date_range("-", year=True)

    @property
    def days_ascii(self) -> str:
        """ "17-21 February", for the home page's title, which already has the year."""
        return self.date_range("-", year=False)

    @property
    def description(self) -> str:
        """The site-wide meta description: the fallback for pages without their own."""
        return (
            "The official Django conference in Europe - run by the community for the community. "
            f"{self.venue.city}, {self.venue.country}, {self.dates_ascii}."
        )

    @property
    def low_price(self) -> int | None:
        return min((ticket.price for ticket in self.tickets), default=None)

    @property
    def doors_open_at(self) -> dt.datetime:
        return timezone.make_aware(dt.datetime.combine(self.start, self.doors_open))


_built: tuple[dict, Event] | None = None


def get_event() -> Event:
    global _built  # noqa: PLW0603
    data = load_json(EVENT_FILE)
    if _built is not None and _built[0] is data:
        return _built[1]
    event = Event(
        name=data["name"],
        site=data["site"].rstrip("/"),
        start=dt.date.fromisoformat(data["start"]),
        end=dt.date.fromisoformat(data["end"]),
        sprints_start=dt.date.fromisoformat(data["sprints_start"]),
        doors_open=dt.time.fromisoformat(data["doors_open"]),
        venue=Venue(**data["venue"]),
        tickets_url=data["tickets_url"],
        tickets=tuple(Ticket(**ticket) for ticket in data.get("tickets", [])),
    )
    _built = (data, event)
    return event
