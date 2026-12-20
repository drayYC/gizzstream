# Adding an Archive

How to add an archive to the Arhchivary. An archive is something like the Internet Archive's Live Music Archive, or Phish.in's Phish archive.

## Add an artist

An artist on archive.org needs no new code. Add an entry to `timemachine/metadata/artists.json` and release it. The box then offers the artist in the Artist menu and under ALL BANDS.

An entry is an object with these keys:

- `id` (required): letters, digits, `.`, `_` and `-`; unique ignoring case. It is also the folder name `<id>_ids`, so it may not start with `Local_` or `Plex_`, or end with `_ids`.
- `find` (required): one of
  - `{"collection": "<id>"}`: the archive.org collection, which must equal the id.
  - `{"phishin": true}`: only for `Phish`.
  - `{"performer": ["Name", ...], "media": ["etree", "audio"]}`: recordings by performer name, with an optional `"identifier": "text"` that the recording's identifier must contain (ignoring case). Names may not hold `"` or `\`.
- `name`: the screen name.
- `years`: `[first, last]`. A band still playing has `null` as the last year. For a performer entry, a recording outside the years is left out.
- `skip`: identifiers to leave out, exactly as written. Performer entries only.

Steps:

1. Edit `artists.json`. A bad entry is dropped, the rest is used, and one warning names it.
2. Run `python tools/artists.py check <id>` on the Mac. It asks archive.org and prints one line per item, `kept` or `skipped` with the reason, then the first and last kept year. It writes nothing. `python tools/artists.py list` shows the whole list.
3. Fix a wrong match with `skip` or a narrower performer name. Check again.
4. Release.

What happens on a box:

- `skip` works at the next start: a skipped item is hidden when the folder loads, with no new download.
- Widening `years`, or changing `performer` or `identifier`, adds recordings the folder never stored. Move that `<id>_ids` folder away (never delete it) so it downloads again.
- A folder whose refresh fails at every start (a folder copied by hand, or one whose first download was cut short, and whose entry was then narrowed) is cured the same way: move the `<id>_ids` folder away.
- A box on ALL BANDS gets the new artist only after ALL BANDS is picked again in the Artist menu.

## Classes to Implement

### TapeDownloader

The TapeDownloader class inherits from the BaseTapeDownloder class.

#### TapeDownloader Data Members

- url
- api -- root URL of the api
- apikey -- Required for some subclasses.
- parms  -- used in requests. Varies by subclass
- headers -- used in requests.

#### Required Methods for TapeDownloaders

- get_all_tapes
  - calls r = requests.get(self.api, headers=self.headers, params=parms) to get data
- get_all_collection_names

### Archive

the Archive class inherits from the BaseArchive class

#### Archive Data Members

- archive_type = "Base Archive"
- url - passed into constructor
- dbpath  - passed into constructor
- collection_list - passed in constructor
- tapes = []
- date_range = date_range
- collection_list = collection_list if isinstance(collection_list, (list, tuple)) else [collection_list]
- idpath = [os.path.join(self.dbpath, f"{collection_list[0]}_ids")]
- downloader - TapeDownloader object
- set_data = None

#### Required Methods for Archives

- load_archive
- best_tape
- year_artists

### Tape

The Tape class inherits from the BaseTape class

#### Tape Data Members

- dbpath path to home of databse
- playable_formats ["Flac", "Shorten", "Ogg Vorbis", "VBR MP3", "MP3"]
- _breaks_added = False
- meta_loaded = False
- format = None
- collection = None
- artist = None
- meta_path = None
- _tracks = []
- _remove_from_archive = False

### Required Methods for Tapes

- stream_only
- compute_score
- venue

### Other Methods for Tapes

- get_metadata
  - this calls requests.get(self.url_metadata, headers=self.headers)
