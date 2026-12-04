# Changelog

## 2026-12-04: first release

- Every contributions and expenditures export for the 2015-2026 city elections, and the
  report page of every one of the 1,256 filed statements, fetched from the city's
  election finance app (`data/original/`, with SHA-256 hashes in `manifest.json`).
- Published tables: contributions and expenditures (current and as filed), committees,
  statements, the committee crosswalk, and provenance.
- Every statement reconciles with its report page: rows, totals, and "To Be Matched".
- Names cleaned, organizations flagged, and nicknames mapped to formal given names with
  a curated table. No street addresses (the exports have none) and no person IDs.
- Committee crosswalk to candidates and ballot measures, with results from
  BoulderPublicData/Election-Results.
- SQLite database and Datasette metadata published to the rolling "latest" release.
- The 2026 data include the 30th-day-after-election reports filed by the fetch date.
