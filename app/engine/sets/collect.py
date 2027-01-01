"""
Slow, polite, resumable collection of DJ sets.

    python -m app.engine.sets.collect mixesdb --minutes 60
    python -m app.engine.sets.collect musicbrainz youtube
    python -m app.engine.sets.collect identify      (no network)
    python -m app.engine.sets.collect traits        (sound of the tracks)

Each source runs alone, one request at a time. Stop it whenever: it resumes
where it was.
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from app.engine import discreet
from app.engine.sets import mixesdb, musicbrainz, store, youtube
from app.logger import log_info, log_warning

_AGENT = "tracklist-research/0.1"
_TIMEOUT = 90


class ServerBusy(Exception):
    """The site asked for rest too many times: stop for today."""


class Pacer:
    """One request, then a pause: at least `gap` seconds, and twice as long
    as the server took to answer. Refusals are waited out, then respected."""

    def __init__(self, gap: float, *, patience: int = 4,
                 rest: float = 120.0, longest: float = 3600.0,
                 sleep=time.sleep) -> None:
        self.gap, self.rest, self.longest = gap, rest, longest
        self.patience, self.refusals = patience, 0
        self.requests = 0
        self._sleep = sleep

    def pause(self, took: float = 0.0) -> None:
        self._sleep(max(self.gap, 2 * took))

    def refused(self, why: str, wait: float = 0.0) -> None:
        self.refusals += 1
        if self.refusals > self.patience:
            raise ServerBusy(why)
        delay = max(wait, min(self.longest,
                              self.rest * 2 ** (self.refusals - 1)))
        log_warning(f"sets: {why}, waiting {delay:.0f} s")
        self._sleep(delay)

    def get(self, url: str, params: dict) -> dict:
        address = f"{url}?{urllib.parse.urlencode(params)}"
        while True:
            start = time.monotonic()
            self.requests += 1
            try:
                request = urllib.request.Request(
                    address, headers={"User-Agent": _AGENT})
                with urllib.request.urlopen(request,
                                            timeout=_TIMEOUT) as answer:
                    body = json.loads(answer.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                # 520-527: the site's shield cannot reach the site itself.
                if e.code not in (403, 429) and not 500 <= e.code < 530:
                    raise
                self.refused(f"HTTP {e.code} from {url}",
                             _seconds(e.headers.get("Retry-After")))
                continue
            except (urllib.error.URLError, TimeoutError,
                    json.JSONDecodeError) as e:
                self.refused(f"no usable answer from {url}: {e}")
                continue
            if "error" in body:
                if body["error"].get("code") != "maxlag":
                    raise RuntimeError(str(body["error"])[:200])
                self.refused("the wiki says it is busy")
                continue
            self.refusals = 0
            self.pause(time.monotonic() - start)
            return body


def _seconds(header: str | None) -> float:
    return float(header) if header and header.isdigit() else 0.0


# MusicBrainz turns away random requests from everybody when it is loaded and
# asks to come back a second later: shorter rests, and many more of them.
_MANNERS = {
    # Their one condition is not to weigh on the server: it asked for a rest
    # 21 times in a night at 10 s, hence slower and resting longer.
    "mixesdb": {"gap": 20.0, "rest": 600.0},
    "musicbrainz": {"gap": 1.5, "rest": 5.0, "longest": 120.0,
                    "patience": 200},
    "youtube": {"gap": 6.0},
}

_IDENTIFY_BATCH = 2000      # short transactions: collectors write meanwhile


def identify(minutes: float) -> dict:
    """Link the tracks collected so far to songs and recordings."""
    conn = store.connect()
    end, done = time.monotonic() + minutes * 60, 0
    while time.monotonic() < end and (
            n := store.identify(conn, _IDENTIFY_BATCH)):
        done += n
    return {"identified_now": done, **store.stats(conn)}


def run(source: str, *, minutes: float, queries: list[str] = (),
        stop=lambda: False) -> dict:
    """Collect from one source for at most `minutes`."""
    conn = store.connect()
    end = time.monotonic() + minutes * 60
    over = lambda: stop() or time.monotonic() > end        # noqa: E731
    found = 0
    pacer = Pacer(**_MANNERS[source])
    try:
        if source == "youtube":
            for query in queries:
                if over():
                    break
                found += youtube.collect(conn, query, pacer.pause)
        elif source == "musicbrainz":
            while not over() and (n := musicbrainz.fetch_next(
                    pacer.get, conn)) is not None:
                found += n
        else:
            for category in mixesdb.CATEGORIES:
                for _ in mixesdb.list_pages(pacer.get, conn, category):
                    if over():
                        break
                while not over() and (n := mixesdb.fetch_next(
                        pacer.get, conn)) is not None:
                    found += n
                    if pacer.requests % 20 == 0:
                        print(category, store.stats(conn), flush=True)
                if over():
                    break
    except ServerBusy as e:
        log_warning(f"sets: {source} stopped, {e}")
    log_info(f"sets: {source} +{found} sets in {pacer.requests} requests")
    return {"source": source, "found": found, "requests": pacer.requests,
            **store.stats(conn)}


def _default_queries() -> list[str]:
    """YouTube searches around the artists the DJ really plays."""
    from collections import Counter

    from app.engine import rekordbox_bridge
    plays = Counter(t["artist"].split(",")[0].strip()
                    for s in rekordbox_bridge.play_history()
                    for t in s["tracks"] if t["artist"])
    return [f"{artist} dj set tracklist" for artist, n in plays.most_common(60)
            if n >= 3 and len(artist) > 2] + [
        f"{style} dj set tracklist" for style in
        ("hard techno", "schranz", "acid techno", "speed garage", "tribe tekno",
         "uk garage", "french touch", "hard groove", "hardtek", "bouncy techno")]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+",
                        choices=["mixesdb", "musicbrainz", "youtube",
                                 "identify", "traits"])
    parser.add_argument("--minutes", type=float, default=60)
    parser.add_argument("--even-hot", action="store_true",
                        help="go on whatever the temperature")
    args = parser.parse_args()
    discreet.settle(mind_heat=not args.even_hot)
    for source in args.sources:
        if source == "identify":
            print(identify(args.minutes), flush=True)
            continue
        if source == "traits":
            from app.engine.sets import traits
            end = time.monotonic() + args.minutes * 60
            print({"measured": traits.collect(
                store.connect(), lambda: time.monotonic() > end)}, flush=True)
            continue
        print(run(source, minutes=args.minutes, queries=_default_queries()
                  if source == "youtube" else ()), flush=True)


if __name__ == "__main__":
    main()
