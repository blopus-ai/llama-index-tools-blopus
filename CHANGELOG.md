# Changelog

## 0.3.0

### Added
- `topics` / `exclude_topics`, settable on the spec or per call, only forwarded when truthy.

### Changed
- **Requires `blopus>=0.5.0`**.


## 0.2.0

### Added
- `include_images`, settable on the tool spec or per call. The docstring tells the agent to
  set it only when the user actually asked for a picture.
- `word_count` on every result, so an agent can spot a stub before spending a fetch on it.

### Changed
- **Requires `blopus>=0.4.0`** — `include_images` raises `TypeError` on older clients.


## 0.1.1

- Add `min_words` to `blopus_search` and to the tool spec's constructor defaults. Only return
  pages with at least that many words. Measured: 10.2% of the news index and 17.3% of the rest
  index are under 120 words.

## 0.1.0

- `BlopusToolSpec` exposing `blopus_search` and `blopus_fetch`.
