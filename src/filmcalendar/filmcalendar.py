from datetime import UTC, datetime, timedelta
from importlib.metadata import PackageNotFoundError, version

import feedgenerator
import pytz
import xxhash
from icalendar import Calendar, Event, vDatetime


class FilmCalendar:
    def __init__(
        self,
        logger,
        calendar_name="Arthouse Movie Calendar",
        theater_name="",
        timezone="US/Pacific",
        site_url="https://github.com/BryantD/film-calendar",
    ):
        try:
            self.__version__ = version("film-calendar")
        except PackageNotFoundError:  # running from source, not installed
            self.__version__ = "0.0.0+unknown"

        self.logger = logger

        self.timezone_string = timezone
        try:
            self.timezone = pytz.timezone(self.timezone_string)
        except pytz.exceptions.UnknownTimeZoneError:
            raise pytz.exceptions.UnknownTimeZoneError(
                f"Timezone {timezone} is unknown by pytz"
            )

        self.calendar_name = calendar_name
        self.theater = theater_name

        self.site_url = site_url

        self.req_headers = {"user-agent": f"movie-calendar/{self.__version__} ({site_url})"}

        self.cal = Calendar()
        self.cal.add("version", "2.0")
        self.cal.add("prodid", f"-//{calendar_name}//NONSGML Event Calendar//EN")
        self.cal.add("x-wr-calname", calendar_name)
        self.cal.add("x-wr-timezone", self.timezone_string)

    def __len__(self):
        return len(self.cal)

    def append_filmcalendar(self, calendar):
        for event in calendar.cal.walk(name="vevent"):
            self.cal.add_component(event)

    def add_event(
        self,
        summary,
        dtstart,
        url,
        duration=timedelta(minutes=120),
        location=None,
    ):
        event = Event()

        # Required components
        event.add("summary", summary)
        event.add("dtstart", dtstart.astimezone(UTC))
        event.add("duration", duration)

        # Optional components
        if url:
            event.add("url", url)
            event.add("description", url)
            # Google Calendar doesn't support the URL field
        if location:
            event.add("location", location)

        # Auto-generated components
        event.add("dtstamp", vDatetime(datetime.now(tz=UTC)))

        uid_hash = xxhash.xxh64()
        uid_hash.update(f"{dtstart}-{url}".encode())
        event.add("uid", uid_hash.hexdigest())

        self.cal.add_component(event)
        self.logger.info(f"Added {summary} at {dtstart}")

    def writerss(self, filename="film_calendar.rss"):
        feed = feedgenerator.Rss201rev2Feed(
            title=self.calendar_name,
            link=self.site_url,
            description=self.calendar_name,
            language="en",
        )

        for event in self.cal.walk(name="vevent"):
            theater_name = event.decoded("location").split(":")[0]
            event_name = event.decoded("summary")
            event_time = event["dtstart"].dt.astimezone(self.timezone).strftime("%b %d, %I:%M %p")
            event_description = f"{theater_name}: {event_name} ({event_time})"
            feed.add_item(
                title=event_description,
                link=event.decoded("url"),
                description=event_description,
                unique_id=event.decoded("uid"),
                unique_id_is_permalink=False,
            )

        self.logger.info(f"writing RSS,{filename}")
        f = open(filename, "w")
        feed.write(f, "utf-8")
        f.close()

    def write(self, filename="film_calendar.ics"):
        self.cal.add("last-modified", vDatetime(datetime.now(tz=self.timezone)))
        self.logger.info(f"writing RSS,{filename}")
        f = open(filename, "wb")
        f.write(self.cal.to_ical())
        f.close()
