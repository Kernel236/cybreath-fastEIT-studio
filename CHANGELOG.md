# Changelog

The changes of CyBreath - fastEIT Studio, one section per release. Versions follow
[Semantic Versioning](https://semver.org/).

## 1.0.0 - not released yet

The first release, with fastEIT 1.0.0.

- Studies, their members and their patients (codes, never names): each person sees only the recordings of their
  studies.
- Upload of Dräger `.bin` files and Timpel exports, one by one or a whole folder; the same file twice is refused.
- Segment: the recording on a timeline, with tidal phases, PEEP trial phases and exclusions, and the image at any
  moment.
- Process in the background with fastEIT; Review of every breath and of the steps of a PEEP trial; Results; Approve.
  An approval stays when a new version of fastEIT gives identical results.
- Export of the approved recordings as CSV tables for statistical analysis, with a `README.txt` that says how to cite
  fastEIT.
- Installation on Linux and macOS with a double click: Docker, PostgreSQL, HTTPS, encrypted daily backups and a
  checked restore.
