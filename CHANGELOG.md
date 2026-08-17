# Changelog

## 0.1.1

- Add `min_words` to `blopus_search` and to the tool spec's constructor defaults. Only return
  pages with at least that many words. Measured: 10.2% of the news index and 17.3% of the rest
  index are under 120 words.

## 0.1.0

- `BlopusToolSpec` exposing `blopus_search` and `blopus_fetch`.
