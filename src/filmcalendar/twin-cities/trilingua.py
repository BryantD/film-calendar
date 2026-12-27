import json
import logging
from datetime import datetime, timedelta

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

    def __str__(self):
        return super().__str__()

    def _scrape_and_save_film_page(self, film_url, headers):
        duration_minutes_re = re.compile(r"(\d+)m")
        duration_re = re.compile(
            r"^\([\d\-\u2010\u2011\u2012\u2013\u2014\u2015]{4,},.* \d+m.*\)"
        )
        film_location = f"{self.theater}: {self.address}"

        try:
            logger.info(f"Fetching film page: {film_url}")
            req = requests.get(film_url, headers=headers, timeout=30)
            req.raise_for_status()
        except Exception as e:
            logger.error(f"Error fetching {self.theater} film page: {e}")
            return

        soup = BeautifulSoup(req.text, "html.parser")

        film_title = soup.find("h1", class_="single-event-title").get_text()

        # Film duration is pretty non-structured so here's a lot of effort to extract it

        # The horrible regex is because Trylon film pages sometimes use en-dash as
        # opposed to a bare dash, so I use this horrible escaped bit to
        # catch every possible dash.
        film_duration_element = soup.find("strong", string=duration_re)
        if film_duration_element:
            film_duration_str = film_duration_element.get_text()
        else:
            # Fallback for duration is 120 minutes
            logger.info(f"Duration not found for {film_url} at {self.theater}")
            film_duration_str = "120m"

        try:
            film_duration = timedelta(
                minutes=int(duration_minutes_re.search(film_duration_str).group(1))
            )
        except Exception as e:
            logger.warning(
                f"{e} while getting duration for {film_url} from {film_duration_str} at {self.theater}"
            )
            film_duration = timedelta(minutes=120)

        # On to showtimes
        for showtime in soup.find_all("div", class_="mt-ticket-field"):
            # As of time of coding, only one label per showtime div
            try:
                showtime_date = datetime.strptime(
                    showtime.find("label").get_text(),
                    "%a %b %d, %Y, %I:%M %p",
                    # "Sun Jul 26, 2026, 1:00 pm"
                )
                showtime_date = self.timezone.localize(showtime_date)
            except Exception as e:
                logger.warning(
                    f"Error: {e} getting showtimes from {film_url} at {self.theater}"
                )

            if showtime_date > self.timezone.localize(datetime.now()):
                self.add_event(
                    summary=film_title,
                    dtstart=showtime_date,
                    duration=film_duration,
                    url=film_url,
                    location=film_location,
                )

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
                    movies[event["name"]] = {
                        "url": event["url"],
                        "duration": event["duration"],
                    }
                    logger.info(f"Found movie {event['name']} at {self.theater}")
                case "ScreeningEvent":
                    # We're getting the title from the description field instead of the
                    # name field because description uses | as a separator, which will be
                    # rarer in titles than a -. If this winds up breaking, the right
                    # workaround is probably to use workPresented.@id as a primary key.
                    screening_movie_name = event["description"].split("|")[0].strip()
                    screenings.append(
                        {
                            "title": screening_movie_name,
                            "start": event["startDate"],
                        }
                    )
                    logger.info(
                        f"Found screening for {screening_movie_name} at {event['startDate']} at {self.theater}"
                    )

        # OK cool we have all the data the JSON blob can give us neatly arranged. Let's
        # make some events.
        for screening in screenings:
            if screening["title"] in movies:
                ...
            else:
                logger.error(
                    f"Screening listed for {screening['title']} but not found in {self.theater} movie list."
                )

        # Find all div.showtimes-description tags and process them into
        # film_showings. All necessary data is on one page, yay!
        # film_pages = []
        # for film_div in soup.find_all("div", class_="showtimes-description"):
        #     film_title = film_div.find("a").get_text()
        #     film_url = film_div.find("a")["href"]
        #     logger.info(f"Found {film_title} at {self.theater}")

        #     # Little bit sus about whether or not this will work for movies
        #     # showing on multiple dates but I can't think of a way to check
        #     # until that actually happens
        #     #
        #     # Like a moron I lost the HTML sample for sold out shows... the
        #     # JSON I found better work.
        #     showdates = film_div.find_all("li", class_="show-date")
        #     for date_li in showdates:
        #         showdate_day = " ".join(date_li.get_text().strip().split())
        #         # Not quite as pretty as traversing back up the DOM and sideways
        #         # to the right sibling, but easier to read.
        #         # Note: soldout shows do not have a tags but other shows do not
        #         # have spans, annoyingly
        #         showtimes = film_div.find_all("span", class_="showtime")
        #         for time_span in showtimes:
        #             showdate_time = time_span.get_text().strip()
        #             logger.info(f"{film_title} showing on {showdate_day} at {showdate_time}")
