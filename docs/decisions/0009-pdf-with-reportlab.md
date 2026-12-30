# 0009 The PDF is laid out with ReportLab

- Status: accepted
- Date: 2026-12-05
- Decided by: assistant, explained to you (reversible)

## Context
The first proposal was WeasyPrint (HTML and CSS to PDF). You asked for a PDF
that is fast, accurate and never breaks. WeasyPrint needs system libraries
(Pango, HarfBuzz) and could not be tested where the code is written.

## Decision
Use ReportLab, a pure-Python library, with its built-in QR code drawing, and
re-open every finished PDF with pypdf to check page count and readable text.
Fonts are found on the machine (Liberation, else DejaVu) and nothing is
downloaded at run time. Text is cleaned so unsupported characters can never
crash a build.

## Consequences
A full edition builds in well under a second, installs with `pip` alone and is
tested end to end, including page count and QR targets. Layout is written in
Python rather than CSS, so design changes mean editing `src/aoc/pdf/render.py`.
