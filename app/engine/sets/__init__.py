"""DJ sets collected from public sources, in one common shape.

    store        SQLite storage (data/sets.db) and the DjSet / SetTrack types
    mixesdb      the wiki of DJ mixes, through its API
    musicbrainz  official DJ mixes, public domain data
    youtube      tracklists written in video descriptions and chapters
    collect      runs them slowly, one request at a time, resumable
"""
