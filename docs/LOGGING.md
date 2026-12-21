## "Architecture"

I mean it's just the bog standard Python logging library, but for the next time I need to figure it out...

Desired log levels are set with `--loglevel`. The CLI entry point instantiates a logger object as `logger` and passes it into the `FilmCalendar` object initialization.

The logger object gets tucked into `self.logger` and is then available to alll the subclasses, where we just call it as such:

`self.logger.info(f"Added {summary} at {dtstart}")`

## Output

All logs go to stdout. I do not care enough to implement a full logging subsystem.

The logs are custom-formatted with this string: 

`format = '{asctime},{levelname:8s},{pathname}:{lineno},{message}', style='{',`

A little verbose but I like having the file and line number of the error handy for debugging purposes.

## Levels

We log at two levels, with a third being possible I guess.

**info** is intended to log all actions -- fetching web pages, writing ICS/RSS files, and so on. I also use this level for logging fallbacks to default behavior that aren't errors. Specifically, if the scraper can't find a duration, it gets logged at this level. I don't need that to generate an email, but I might want it for debugging. If I was less lazy I'd fit in a debug level.

**warning** is for issues that I should look into but aren't immediately fatal. This is the whole point of doing this work -- I want to catch the recurring issue where a theater redesigns its web pages and I get zero movies back. 

**critical** is for problems which prevent the script from proceeding. We have none of these as of this writing.
