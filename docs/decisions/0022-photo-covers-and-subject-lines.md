# 0022 A different front-page photo each day, and a subject line from the news

- Status: accepted (extends 0018 and 0011)
- Date: 2026-12-30
- Decided by: you supplied the photos and asked for a new one every day, and for a thought-provoking subject line

## Decision
- 34 photos live in `assets/covers`, named by serial number (`01.jpg` to `34.jpg`). One of the 35 supplied was an exact copy.
- They are shuffled, and every photo is used before any returns. Neither the same photo nor the same scene appears two
  days running. The same day always gets the same photo, so a rebuild does not change it.
- Each photo is cropped so the cup sits right of the text, mirrored where the left side was busy (noted in `photos.yaml`),
  and darkened only as far as the text needs to be readable.
- The email subject is the lead headline, shortened at a natural break if needed, and a short question about its theme.
  Breaches and hacks have their own questions. The questions are in `config/learning.yaml` under `subjects`.
- You then asked for the name back, to see where the email comes from, so the subject starts with "AI Over Coffee:".
  `email.subject_prefix` in the settings changes it. The sender is shown as "AI Over Coffee" too.
- The email opens with the day's photo and the paper's name drawn on it, because mail programs do not reliably put text
  over a picture. The photo is inside the email, so nothing is loaded from a server and opening it is not tracked.
- Every page is checked to be A4.

## Consequences
- The drawn cup, whose ring showed the day's sources, appears only if there are no photos. Page 2 still has the chart.
- The subject is made by rules, not by an AI model, so its question can feel general.
