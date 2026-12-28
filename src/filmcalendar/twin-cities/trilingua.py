import json
import logging
import re
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

from filmcalendar import filmcalendar

# Configure logging
logger = logging.getLogger(__name__)


class FilmCalendarTrilinguaCinema(filmcalendar.FilmCalendar):
    def __init__(self, **kwds):
        super().__init__(**kwds)
        self.address = "1105 Greenbrier St., Saint Paul, MN 55106"
        self.base_url = "https://trilinguacinema.org"
        self.coming_soon_url = f"{self.base_url}/coming-soon/"
        # The Coming Soon page seems better than the calendar page, simply
        # because the calendar page is limited to the current month and thus
        # does not include all scheduled films

        self.film_location = f"{self.theater}: {self.address}"

    def __str__(self):
        return super().__str__()

    def fetch_films(self):
        """Fetch films from Trilingua."""

        try:
            logger.info(
                f"Fetching coming soon page for {self.theater}: {self.coming_soon_url}"
            )
            req = requests.get(
                self.coming_soon_url, headers=self.req_headers, timeout=30
            )
            req.raise_for_status()
        except Exception as e:
            logger.error(f"Error fetching {self.theater} calendar: {e}")
            raise

        soup = BeautifulSoup(req.text, "html.parser")

        # Another theater that dumps a big blob of JSON in front of the HTML --
        # there must be some backend software that does this, I've seen the
        # pattern a lot. We're gonna build a list of films and then another list
        # of screenings. I could get all the info I needed from the screening
        # event record but this gives me a belt and suspenders check against
        # errors.
        try:
            film_json_str = soup.find("script", type="application/ld+json").get_text()
            film_json = json.loads(film_json_str)
        except (AttributeError, json.decoder.JSONDecodeError) as e:
            logger.error(f"Error getting or parsing JSON blob for {self.theater}: {e}")

        movies = {}
        screenings = []

        for event in film_json["@graph"]:
            match event["@type"]:
                case "Movie":
                    # Example duration: "duration": "PT1H50M"
                    duration_match = re.search(r"(PT)*((\d+)H)*((\d+)M)*", event["duration"])
                    duration = timedelta(
                        hours = int(duration_match.group(3)) or 0,
                        minutes = int(duration_match.group(5)) or 0,
                    )
                    movies[event["name"]] = {
                        "url": event["url"],
                        "duration": duration,
                    }
                    logger.info(f"Found movie {event['name']} at {self.theater}")
                case "ScreeningEvent":
                    # We're getting the title from the description field instead of the
                    # name field because description uses | as a separator, which will be
                    # rarer in titles than a -. If this winds up breaking, the right
                    # workaround is probably to use workPresented.@id as a primary key.
                    screening_movie_name = event["description"].split("|")[0].strip()
                    showtime_date = datetime.fromisoformat(
                        event["startDate"]
                    ).astimezone(timezone.utc)

                    screenings.append(
                        {
                            "title": screening_movie_name,
                            "start": showtime_date,
                        }
                    )
                    logger.info(
                        f"Found screening for {screening_movie_name} at {showtime_date} at {self.theater}"
                    )

        # OK cool we have all the data the JSON blob can give us neatly arranged. Let's
        # make some events.
        for screening in screenings:
            if screening["title"] in movies:
                self.add_event(
                    summary=screening["title"],
                    dtstart=screening["start"],
                    duration=movies[screening["title"]]["duration"],
                    url=movies[screening["title"]]["url"],
                    location=self.film_location,
                )

            else:
                # Leaving this as an error for now because it shouldn't happen
                logger.error(
                    f"Screening listed for {screening['title']} but not found in {self.theater} movie list."
                )
